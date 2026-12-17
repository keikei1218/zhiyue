"""预约路由（S4-3 创建 + S4-4 列表/详情 + S4-5 取消/提前结束 + S5-1 签到）。

- ``POST /api/bookings``                 创建预约（学生本人，身份取自 Token）
- ``GET  /api/bookings``                 本人预约列表（分页 + 状态筛选 + 数据隔离）
- ``GET  /api/bookings/{id}``            本人预约详情（越权保护）
- ``POST /api/bookings/{id}/cancel``     取消本人预约（PENDING_APPROVAL / PENDING_CHECKIN）
- ``POST /api/bookings/{id}/finish``     提前结束本人预约（CHECKED_IN）
- ``POST /api/bookings/{id}/checkin``    扫码签到本人预约（PENDING_CHECKIN -> CHECKED_IN）

审批在 admin_bookings 中实现；签到见 S5-1。
"""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, Query, UploadFile, File
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core import scopes
from app.core.codes import Code
from app.core.database import DB_READY, get_db
from app.core.responses import ApiError, ok
from app.core.time_utils import format_shanghai
from app.models.booking import Booking, BookingCheckin
from app.models.booking_status import BOOKING_STATUSES, BOOKING_STATUS_CHECKED_IN
from app.models.user import User
from app.schemas.booking import (
    BookingCreateRequest,
    BookingDetailData,
    BookingListData,
    BookingListItem,
    CheckinData,
    CheckinRequest,
    NumericCheckinRequest,
)
from app.services.booking_service import (
    cancel_booking,
    checkin_booking,
    checkin_booking_by_numeric_code,
    create_booking,
    finish_booking,
    get_my_booking,
    list_my_bookings,
)
from app.services.storage_service import (
    StorageError,
    StorageUnavailable,
    storage_service,
)

logger = logging.getLogger("app.booking")

router = APIRouter(prefix="/bookings", tags=["bookings"])


def _require_db() -> None:
    """数据库未就绪时返回 500（系统故障，非认证失败）。"""
    if not DB_READY:
        raise ApiError(Code.INTERNAL_ERROR, "服务暂时不可用", http_status=500)


@router.post("")
def create_booking_endpoint(
    payload: BookingCreateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """创建预约。

    - 预约人身份一律取自 Token，不接受客户端传入 user_id（Schema 已 ``extra=forbid``）；
    - 仅纯学生可创建（管理员账号不具备学生预约资格，返回 403）；
    - 所有业务规则由服务层在同一事务内最终判定。
    """
    _require_db()

    if not scopes.is_student(user):
        raise ApiError(Code.FORBIDDEN, "仅学生可创建预约", http_status=403)

    data = create_booking(db, user=user, payload=payload)
    return ok(data.model_dump())


@router.get("")
def list_my_bookings_endpoint(
    status: str | None = Query(None, description="按预约状态筛选（七种正式状态之一）"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """本人预约列表。

    - 身份一律取自 Token，用户 ID 由后端确定，不接受客户端传入；
    - 仅纯学生可查询（管理员账号不具备学生预约资格，返回 403）；
    - status 非空时校验为七种正式状态之一，非法值返回 422（10002）；
    - 分页参数遵循契约：page 从 1 开始，page_size 范围 1–100。
    """
    _require_db()

    if not scopes.is_student(user):
        raise ApiError(Code.FORBIDDEN, "仅学生可查询本人预约", http_status=403)

    if status is not None and status not in BOOKING_STATUSES:
        raise ApiError(Code.VALIDATION_ERROR, "status 不是合法的预约状态", http_status=422)

    items, total = list_my_bookings(
        db, user_id=user.id, page=page, page_size=page_size, status=status
    )
    rows = [_to_list_item(b) for b in items]
    data = BookingListData(items=rows, total=total, page=page, page_size=page_size)
    return ok(data.model_dump())


@router.get("/{booking_id}")
def get_my_booking_endpoint(
    booking_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """本人预约详情。

    - 身份一律取自 Token；
    - 仅允许读取本人预约：``booking_id`` 与 ``user_id`` 同时匹配才返回；
    - 不存在 / 非本人预约统一返回 404，不泄露其他用户预约的存在性；
    - 详情字段仅在数据真实存在时返回，不伪造审批 / 签到 / 扣分信息。
    """
    _require_db()

    if not scopes.is_student(user):
        raise ApiError(Code.FORBIDDEN, "仅学生可查询本人预约", http_status=403)

    booking = get_my_booking(db, user_id=user.id, booking_id=booking_id)
    if booking is None:
        raise ApiError(Code.NOT_FOUND, "预约不存在", http_status=404)

    return ok(_to_detail(booking).model_dump())


@router.post("/{booking_id}/cancel")
def cancel_booking_endpoint(
    booking_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """取消本人预约。

    - 身份一律取自 Token，不接受客户端传入 user_id；
    - 仅纯学生可取消（管理员账号不具备学生预约资格，返回 403）；
    - 仅 ``PENDING_APPROVAL`` / ``PENDING_CHECKIN`` 且未开始可取消；
    - 越权 / 不存在统一 404；状态不允许 / 已开始返回 400（30011）。
    """
    _require_db()

    if not scopes.is_student(user):
        raise ApiError(Code.FORBIDDEN, "仅学生可取消预约", http_status=403)

    data = cancel_booking(db, user=user, booking_id=booking_id)
    return ok(data.model_dump())


@router.post("/{booking_id}/finish")
def finish_booking_endpoint(
    booking_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """提前结束本人预约。

    - 身份一律取自 Token；
    - 仅纯学生可提前结束（管理员账号不具备学生预约资格，返回 403）；
    - 仅 ``CHECKED_IN`` 状态可提前结束，其他状态一律拒绝；
    - 越权 / 不存在统一 404；状态不允许返回 400（30011）。
    """
    _require_db()

    if not scopes.is_student(user):
        raise ApiError(Code.FORBIDDEN, "仅学生可提前结束预约", http_status=403)

    data = finish_booking(db, user=user, booking_id=booking_id)
    return ok(data.model_dump())


@router.post("/{booking_id}/checkin")
def checkin_booking_endpoint(
    booking_id: int,
    payload: CheckinRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """扫码签到本人预约（S5-1）。

    - 身份一律取自 Token，不接受客户端传入 user_id / check_in_at / status；
    - 仅纯学生可签到（管理员账号不具备学生预约资格，返回 403）；
    - 仅 ``PENDING_CHECKIN`` 可签到，其余状态返回 400（30011）；
    - 凭证 / 场地 / 时间窗口校验由服务层最终裁决；
    - 越权 / 不存在统一 404。
    """
    _require_db()

    if not scopes.is_student(user):
        raise ApiError(Code.FORBIDDEN, "仅学生可签到", http_status=403)

    data = checkin_booking(
        db,
        user=user,
        booking_id=booking_id,
        venue_id=payload.venue_id,
        qr_token=payload.qr_token,
    )
    return ok(CheckinData(**data).model_dump())


@router.post("/{booking_id}/checkin/numeric")
def checkin_numeric_booking_endpoint(
    booking_id: int,
    payload: NumericCheckinRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """数字码签到本人预约（签到双通道：数字码备用入口）。

    - 身份一律取自 Token，不接受客户端传入 user_id / check_in_at / status；
    - 仅纯学生可签到（管理员账号不具备学生预约资格，返回 403）；
    - 与二维码签到复用同一套前置校验与状态转换（``_checkin_precheck`` +
      ``_complete_checkin``），仅凭证判定改为数字码；
    - 数字码校验失败统一 30013，并累加错误次数（错误次数限制）；
    - 校验通过标记一次性消费（``used_at``），不可重复签到；
    - 越权 / 不存在统一 404。
    """
    _require_db()

    if not scopes.is_student(user):
        raise ApiError(Code.FORBIDDEN, "仅学生可签到", http_status=403)

    code = (payload.code or "").strip()
    if not code:
        raise ApiError(Code.VALIDATION_ERROR, "数字码不能为空", http_status=422)

    # 数字码校验失败时，错误次数累加已在服务层 find_valid_numeric_code 内
    # 以独立短事务完成（不依赖本事务），此处无需额外处理。
    data = checkin_booking_by_numeric_code(
        db,
        user=user,
        booking_id=booking_id,
        venue_id=payload.venue_id,
        code=code,
    )
    return ok(CheckinData(**data).model_dump())


def _venue_display_name(booking) -> str:
    """预约关联场地的可读名称（display_name 优先，缺失回退 name）。

    阶段七：预约列表/详情必须用中文可读名称，不把内部 name（技术编码）展示给学生。
    """
    venue = booking.venue
    if venue is None:
        return ""
    return (venue.display_name or venue.name or "").strip() or (venue.name or "")


def _to_list_item(booking) -> BookingListItem:
    """Booking -> 列表项（venue_name 经 JOIN 后的 relationship 冗余返回）。"""
    return BookingListItem(
        id=booking.id,
        booking_no=booking.booking_no,
        venue_id=booking.venue_id,
        venue_name=_venue_display_name(booking),
        start_at=format_shanghai(booking.start_at),
        end_at=format_shanghai(booking.end_at),
        status=booking.status,
        expected_participants=booking.expected_participants,
        activity_type=booking.activity_type,
        has_external_participants=booking.has_external_participants,
        requested_equipment=booking.requested_equipment,
        created_at=format_shanghai(booking.created_at) if booking.created_at else None,
    )


def _to_detail(booking) -> BookingDetailData:
    """Booking -> 详情（在列表项基础上补充仅详情可见字段）。"""
    item = _to_list_item(booking)
    return BookingDetailData(
        **item.model_dump(),
        user_id=booking.user_id,
        check_in_at=format_shanghai(booking.check_in_at) if booking.check_in_at else None,
        actual_end_at=format_shanghai(booking.actual_end_at) if booking.actual_end_at else None,
        credit_deduction=booking.credit_deduction,
        approved_by=booking.approved_by,
        approved_at=format_shanghai(booking.approved_at) if booking.approved_at else None,
        approve_comment=booking.approve_comment,
        matched_rules=booking.matched_rules,
    )


# --------------------------------------------------------------------------
# 阶段八：签到照片（私有存储，签到业务规则不变）
# --------------------------------------------------------------------------

def _get_own_checked_in_booking(db: Session, *, user: User, booking_id: int) -> Booking:
    """定位本人已签到的预约（用于签到照片上传 / 读取）。

    - 越权 / 不存在统一 404（不泄露存在性）；
    - 仅 CHECKED_IN 状态可关联照片（未签到不能补照片，不绕过签到规则）；
    - 仅预约人本人可操作（管理员查看照片属后续扩展，本阶段不放开）。
    """
    booking = (
        db.query(Booking)
        .filter(Booking.id == booking_id, Booking.user_id == user.id)
        .first()
    )
    if booking is None:
        raise ApiError(Code.NOT_FOUND, "预约不存在", http_status=404)
    if booking.status != BOOKING_STATUS_CHECKED_IN:
        raise ApiError(Code.BAD_REQUEST, "仅已签到的预约可上传签到照片", http_status=400)
    return booking


@router.post("/{booking_id}/checkin/photo")
async def upload_checkin_photo_endpoint(
    booking_id: int,
    file: UploadFile = File(..., description="签到照片"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """上传本人已签到预约的照片（阶段八，私有存储）。

    - 仅预约人本人可上传；仅 CHECKED_IN 状态可上传；
    - 不改变签到状态 / 签到时间，不伪造签到记录；
    - 照片私有存储，数据库仅保存对象 key。
    """
    _require_db()
    if not scopes.is_student(user):
        raise ApiError(Code.FORBIDDEN, "仅学生可上传签到照片", http_status=403)

    booking = _get_own_checked_in_booking(db, user=user, booking_id=booking_id)

    data = await file.read()
    try:
        result = storage_service.upload_image(
            filename=file.filename or "checkin-photo",
            content_type=file.content_type,
            data=data,
        )
    except StorageUnavailable as exc:
        from fastapi.responses import JSONResponse
        from app.core.responses import fail

        return JSONResponse(
            status_code=503,
            content=fail(Code.INTERNAL_ERROR, f"对象存储不可用：{exc}"),
        )
    except StorageError as exc:
        raise ApiError(Code.VALIDATION_ERROR, str(exc), http_status=422)

    # 若此前已有照片，覆盖 key（旧对象删除属可选清理，本阶段不强制）。
    checkin = db.query(BookingCheckin).filter(BookingCheckin.booking_id == booking.id).first()
    if checkin is None:
        # 理论上已签到必然存在 checkin 记录；防御性兜底，不伪造 check_in_at。
        checkin = BookingCheckin(
            booking_id=booking.id,
            qr_token=None,
            check_in_at=booking.check_in_at,
        )
        db.add(checkin)
    checkin.photo_key = result.object_key
    db.commit()

    return ok(
        {
            "booking_id": booking.id,
            "photo_key": result.object_key,
            "url": storage_service.get_access_url(result.object_key),
        }
    )


@router.get("/{booking_id}/checkin/photo")
def get_checkin_photo_url_endpoint(
    booking_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """获取本人已签到预约的签到照片临时访问 URL（私有存储）。

    - 仅预约人本人可读取（越权 / 不存在统一 404）；
    - 返回短时签名 URL（s3）或本地可访问地址（local）。
    """
    _require_db()
    if not scopes.is_student(user):
        raise ApiError(Code.FORBIDDEN, "仅学生可读取签到照片", http_status=403)

    booking = _get_own_checked_in_booking(db, user=user, booking_id=booking_id)

    checkin = db.query(BookingCheckin).filter(BookingCheckin.booking_id == booking.id).first()
    if checkin is None or not checkin.photo_key:
        raise ApiError(Code.NOT_FOUND, "签到照片不存在", http_status=404)

    return ok(
        {
            "booking_id": booking.id,
            "photo_key": checkin.photo_key,
            "url": storage_service.get_access_url(checkin.photo_key),
        }
    )
