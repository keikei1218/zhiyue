"""S5-1-A：服务端 QR 凭证环境门控（纯判定 + 真实 MySQL + TestClient）。

覆盖任务书「一、S5-1 前置修复 A」要求的全部用例：
- development/test 环境 + development 凭证：允许；production + development：拒绝；
- 过期 / 撤销 / 错误场地 / 缺少 mode / 非法 mode / 来源不明 legacy / 未知 APP_ENV：拒绝；
- 正式 production 凭证按正式模式校验（三种已知环境均允许，legacy 来源仍拒绝）；
- 客户端伪造 mode 被 Schema extra=forbid 拒绝；
- seed 脚本在 production 环境生成 development 凭证被拒绝且不写库。

数据隔离：全部使用 ``S52T_QR<run>`` 前缀，按 ID 精确清理；
不触碰 S4-8 的 10776/10780、S5-1 人工预约 11675 与 15 条历史残留。
"""
from __future__ import annotations

import uuid
from datetime import datetime, time, timedelta

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.database import get_session_factory
from app.core.jwt_token import create_access_token
from app.core.security import hash_password
from app.core.time_utils import now_shanghai
from app.main import app
from app.models.audit_log import AuditLog
from app.models.booking import Booking, BookingCheckin
from app.models.booking_status import BOOKING_STATUS_PENDING_CHECKIN
from app.models.credit import CreditAccount
from app.models.user import User
from app.models.user_role import UserRole
from app.models.venue import Venue, VenueHours
from app.models.venue_qr_credential import (
    CREDENTIAL_ISSUANCE_LEGACY,
    CREDENTIAL_ISSUANCE_SEED_TOOL,
    CREDENTIAL_MODE_DEVELOPMENT,
    CREDENTIAL_MODE_PRODUCTION,
    VenueQrCredential,
)
from app.services.qr_credential import (
    REASON_DEV_CREDENTIAL_NOT_ALLOWED,
    REASON_EXPIRED,
    REASON_INVALID_MODE,
    REASON_MISSING_MODE,
    REASON_OK,
    REASON_REVOKED,
    REASON_UNKNOWN_APP_ENV,
    REASON_UNTRUSTED_ISSUANCE,
    REASON_VENUE_MISMATCH,
    validate_credential,
)

client = TestClient(app)
RUN_ID = "S52T_QR" + datetime.now().strftime("%m%d%H%M%S")
QR_MISMATCH = 30013


def _db():
    return get_session_factory()()


# --------------------------------------------------------------------------
# 1. 纯判定函数：穷举环境 / mode / issuance 边界（服务端门控的唯一判定入口）
# --------------------------------------------------------------------------
def _v(*, app_env="development", mode=CREDENTIAL_MODE_DEVELOPMENT,
       issuance=CREDENTIAL_ISSUANCE_SEED_TOOL, active=True, expires_at=None,
       venue_id=1, expected_venue_id=1):
    return validate_credential(
        app_env=app_env, mode=mode, issuance=issuance, is_active=active,
        expires_at=expires_at, venue_id=venue_id,
        expected_venue_id=expected_venue_id, now=now_shanghai(),
    )


@pytest.mark.parametrize("app_env", ["development", "test"])
def test_dev_credential_allowed_in_development_and_test(app_env):
    assert _v(app_env=app_env) == (True, REASON_OK)


@pytest.mark.parametrize("app_env", ["production", "staging", "", None, "PRODUCTION"])
def test_dev_credential_rejected_outside_dev_envs(app_env):
    allowed, reason = _v(app_env=app_env)
    assert allowed is False
    assert reason in (REASON_DEV_CREDENTIAL_NOT_ALLOWED, REASON_UNKNOWN_APP_ENV)


@pytest.mark.parametrize("app_env", ["development", "test", "production"])
def test_production_credential_allowed_in_all_known_envs(app_env):
    assert _v(app_env=app_env, mode=CREDENTIAL_MODE_PRODUCTION) == (True, REASON_OK)


def test_unknown_app_env_rejects_even_production_credential():
    assert _v(app_env="qa", mode=CREDENTIAL_MODE_PRODUCTION)[1] == REASON_UNKNOWN_APP_ENV


@pytest.mark.parametrize("mode", [None, "", "legacy_unclassified", "Production", "hacker", 1])
def test_missing_or_invalid_mode_fails_closed(mode):
    allowed, reason = _v(mode=mode)
    assert allowed is False
    assert reason in (REASON_MISSING_MODE, REASON_INVALID_MODE)


def test_untrusted_issuance_fails_closed():
    assert _v(issuance=CREDENTIAL_ISSUANCE_LEGACY)[1] == REASON_UNTRUSTED_ISSUANCE
    assert _v(mode=CREDENTIAL_MODE_PRODUCTION, issuance=CREDENTIAL_ISSUANCE_LEGACY)[1] == REASON_UNTRUSTED_ISSUANCE
    assert _v(issuance=None)[1] == REASON_UNTRUSTED_ISSUANCE


def test_revoked_expired_wrong_venue_fails_closed():
    now = now_shanghai()
    assert _v(active=False)[1] == REASON_REVOKED
    assert _v(expires_at=now - timedelta(minutes=1))[1] == REASON_EXPIRED
    assert _v(expires_at=now + timedelta(minutes=5)) == (True, REASON_OK)
    assert _v(venue_id=2)[1] == REASON_VENUE_MISMATCH


# --------------------------------------------------------------------------
# 2. 真实 MySQL + TestClient：门控必须落在服务端验证入口
# --------------------------------------------------------------------------
@pytest.fixture(scope="module")
def env_ctx():
    s = _db()
    venue_ids: list[int] = []
    user_ids: list[int] = []
    booking_ids: list[int] = []
    credential_ids: list[int] = []

    venues = []
    for suffix in ("A", "B"):
        v = Venue(name=f"{RUN_ID}_{suffix}", status="ENABLED", capacity=10, location="门控测试场地")
        s.add(v)
        s.flush()
        s.add(VenueHours(venue_id=v.id, weekday=None, open_time=time(0), close_time=time(23, 59)))
        venues.append(v)
        venue_ids.append(v.id)

    u = User(
        student_no=f"{RUN_ID}_A", name="门控测试学生",
        password_hash=hash_password("S52test!pass"), is_active=True,
    )
    s.add(u)
    s.flush()
    s.add(UserRole(user_id=u.id, role="STUDENT"))
    s.add(CreditAccount(user_id=u.id, score=100, suspended_until=None))
    token, _ = create_access_token(u.id)
    user_ids.append(u.id)
    s.commit()

    data = {
        "venue_a": venues[0], "venue_b": venues[1],
        "user": u, "token": token,
        "_venue_ids": venue_ids, "_user_ids": user_ids,
        "_booking_ids": booking_ids, "_credential_ids": credential_ids,
    }
    yield data

    cleanup = _db()
    try:
        cleanup.query(VenueQrCredential).filter(
            VenueQrCredential.id.in_(credential_ids)
        ).delete(synchronize_session=False)
        cleanup.query(BookingCheckin).filter(
            BookingCheckin.booking_id.in_(booking_ids)
        ).delete(synchronize_session=False)
        cleanup.query(AuditLog).filter(
            AuditLog.target_type == "booking", AuditLog.target_id.in_(booking_ids)
        ).delete(synchronize_session=False)
        cleanup.query(Booking).filter(Booking.id.in_(booking_ids)).delete(synchronize_session=False)
        cleanup.query(CreditAccount).filter(
            CreditAccount.user_id.in_(user_ids)
        ).delete(synchronize_session=False)
        for vid in venue_ids:
            obj = cleanup.get(Venue, vid)
            if obj is not None:
                cleanup.delete(obj)
        for uid in user_ids:
            obj = cleanup.get(User, uid)
            if obj is not None:
                cleanup.delete(obj)
        cleanup.commit()
    finally:
        cleanup.close()
        s.close()


def _new_booking(env_ctx) -> int:
    s = _db()
    try:
        now = now_shanghai()
        b = Booking(
            booking_no="T" + uuid.uuid4().hex[:31],
            venue_id=env_ctx["venue_a"].id,
            user_id=env_ctx["user"].id,
            start_at=now,
            end_at=now + timedelta(minutes=30),
            status=BOOKING_STATUS_PENDING_CHECKIN,
        )
        s.add(b)
        s.commit()
        env_ctx["_booking_ids"].append(b.id)
        return b.id
    finally:
        s.close()


def _new_cred(env_ctx, *, mode=CREDENTIAL_MODE_DEVELOPMENT,
              issuance=CREDENTIAL_ISSUANCE_SEED_TOOL, active=True,
              expires_at=None, venue=None) -> VenueQrCredential:
    s = _db()
    try:
        c = VenueQrCredential(
            venue_id=(venue or env_ctx["venue_a"]).id,
            token="QR" + uuid.uuid4().hex[:40],
            mode=mode,
            issuance=issuance,
            is_active=active,
            expires_at=expires_at,
        )
        s.add(c)
        s.commit()
        env_ctx["_credential_ids"].append(c.id)
        return s.query(VenueQrCredential).filter(VenueQrCredential.id == c.id).one()
    finally:
        s.close()


def _checkin(env_ctx, bid, cred_token, monkeypatch=None, app_env=None, extra=None):
    if monkeypatch is not None and app_env is not None:
        monkeypatch.setattr(settings, "app_env", app_env)
    payload = {"venue_id": env_ctx["venue_a"].id, "qr_token": cred_token}
    if extra:
        payload.update(extra)
    resp = client.post(
        f"/api/bookings/{bid}/checkin",
        json=payload,
        headers={"Authorization": f"Bearer {env_ctx['token']}"},
    )
    return resp.status_code, resp.json()


@pytest.mark.parametrize("app_env,expect_ok", [("development", True), ("test", True), ("production", False)])
def test_http_dev_credential_env_gate(env_ctx, monkeypatch, app_env, expect_ok):
    cred = _new_cred(env_ctx, mode=CREDENTIAL_MODE_DEVELOPMENT)
    bid = _new_booking(env_ctx)
    st, body = _checkin(env_ctx, bid, cred.token, monkeypatch, app_env)
    if expect_ok:
        assert st == 200 and body["data"]["status"] == "CHECKED_IN", body
    else:
        assert st == 400 and body["code"] == QR_MISMATCH, body
        # 被拒绝后预约必须仍是 PENDING_CHECKIN（没有副作用）。
        s = _db()
        try:
            assert s.get(Booking, bid).status == BOOKING_STATUS_PENDING_CHECKIN
        finally:
            s.close()


@pytest.mark.parametrize("app_env", ["development", "test", "production"])
def test_http_production_credential_accepted(env_ctx, monkeypatch, app_env):
    cred = _new_cred(env_ctx, mode=CREDENTIAL_MODE_PRODUCTION)
    bid = _new_booking(env_ctx)
    st, body = _checkin(env_ctx, bid, cred.token, monkeypatch, app_env)
    assert st == 200 and body["data"]["status"] == "CHECKED_IN", body


def test_http_expired_credential_rejected(env_ctx, monkeypatch):
    cred = _new_cred(env_ctx, expires_at=now_shanghai() - timedelta(hours=1))
    bid = _new_booking(env_ctx)
    st, body = _checkin(env_ctx, bid, cred.token, monkeypatch, "development")
    assert st == 400 and body["code"] == QR_MISMATCH, body


def test_http_revoked_credential_rejected(env_ctx, monkeypatch):
    cred = _new_cred(env_ctx, active=False)
    bid = _new_booking(env_ctx)
    st, body = _checkin(env_ctx, bid, cred.token, monkeypatch, "development")
    assert st == 400 and body["code"] == QR_MISMATCH, body


def test_http_wrong_venue_credential_rejected(env_ctx, monkeypatch):
    cred = _new_cred(env_ctx, venue=env_ctx["venue_b"])
    bid = _new_booking(env_ctx)
    st, body = _checkin(env_ctx, bid, cred.token, monkeypatch, "development")
    assert st == 400 and body["code"] == QR_MISMATCH, body


def test_http_legacy_credential_rejected_in_every_env(env_ctx, monkeypatch):
    """0006 迁移前的历史凭证（issuance=legacy）不得被当成正凭证。"""
    for app_env in ("development", "production"):
        for mode in (CREDENTIAL_MODE_DEVELOPMENT, CREDENTIAL_MODE_PRODUCTION):
            cred = _new_cred(env_ctx, mode=mode, issuance=CREDENTIAL_ISSUANCE_LEGACY)
            bid = _new_booking(env_ctx)
            st, body = _checkin(env_ctx, bid, cred.token, monkeypatch, app_env)
            assert st == 400 and body["code"] == QR_MISMATCH, (app_env, mode, body)


def test_http_invalid_mode_rejected(env_ctx, monkeypatch):
    # mode 列宽 16，DB 层用例使用短非法值；超长值同样由纯判定函数覆盖。
    for mode in ("", "legacy", "Production", "hacker"):
        cred = _new_cred(env_ctx, mode=mode)
        bid = _new_booking(env_ctx)
        st, body = _checkin(env_ctx, bid, cred.token, monkeypatch, "development")
        assert st == 400 and body["code"] == QR_MISMATCH, (mode, body)


def test_http_unknown_app_env_rejects_everything(env_ctx, monkeypatch):
    for mode in (CREDENTIAL_MODE_DEVELOPMENT, CREDENTIAL_MODE_PRODUCTION):
        cred = _new_cred(env_ctx, mode=mode)
        bid = _new_booking(env_ctx)
        st, body = _checkin(env_ctx, bid, cred.token, monkeypatch, "staging")
        assert st == 400 and body["code"] == QR_MISMATCH, (mode, body)


def test_db_rejects_insert_without_mode(env_ctx):
    """0006 移除 mode 默认值后，缺少 mode 的 INSERT 在数据库层直接失败（fail-closed）。"""
    from sqlalchemy.exc import IntegrityError, OperationalError, StatementError

    s = _db()
    try:
        with pytest.raises((IntegrityError, OperationalError, StatementError)):
            s.add(VenueQrCredential(
                venue_id=env_ctx["venue_a"].id,
                token="QR" + uuid.uuid4().hex[:40],
                issuance=CREDENTIAL_ISSUANCE_SEED_TOOL,
                is_active=True,
            ))
            s.commit()
        s.rollback()
    finally:
        s.close()


def test_client_cannot_forge_mode(env_ctx, monkeypatch):
    """客户端提交 mode 属于服务端字段，Schema extra=forbid 必须拒绝（422）。"""
    cred = _new_cred(env_ctx, mode=CREDENTIAL_MODE_DEVELOPMENT)
    bid = _new_booking(env_ctx)
    st, body = _checkin(
        env_ctx, bid, cred.token, monkeypatch, "production",
        extra={"mode": "production", "issuance": "seed_tool"},
    )
    assert st == 422, body


# --------------------------------------------------------------------------
# 3. seed 脚本：production 环境拒绝生成 development 凭证（真实 MySQL 不写库）
# --------------------------------------------------------------------------
def test_seed_script_rejects_dev_credential_in_production(env_ctx):
    import importlib.util
    from pathlib import Path

    script = Path(__file__).resolve().parents[1] / "scripts" / "seed_venue_qr.py"
    spec = importlib.util.spec_from_file_location("seed_venue_qr_under_test", script)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    s = _db()
    try:
        before = s.query(VenueQrCredential).count()
        with pytest.raises(SystemExit) as exc:
            mod.create_credential(
                s, env_ctx["venue_a"].id, CREDENTIAL_MODE_DEVELOPMENT, 24,
                app_env="production",
            )
        assert exc.value.code == 1
        s.rollback()
        # 拒绝不能写库。
        assert s.query(VenueQrCredential).count() == before

        # development/test 环境可生成；显式写入 mode 与可信签发来源。
        cred = mod.create_credential(
            s, env_ctx["venue_a"].id, CREDENTIAL_MODE_DEVELOPMENT, 24,
            app_env="test",
        )
        env_ctx["_credential_ids"].append(cred.id)
        assert cred.mode == CREDENTIAL_MODE_DEVELOPMENT
        assert cred.issuance == CREDENTIAL_ISSUANCE_SEED_TOOL

        # 正式凭证在 production 环境按正式模式生成，不受测试码门控影响。
        cred2 = mod.create_credential(
            s, env_ctx["venue_a"].id, CREDENTIAL_MODE_PRODUCTION, None,
            app_env="production",
        )
        env_ctx["_credential_ids"].append(cred2.id)
        assert cred2.mode == CREDENTIAL_MODE_PRODUCTION
        assert cred2.issuance == CREDENTIAL_ISSUANCE_SEED_TOOL
    finally:
        s.close()
