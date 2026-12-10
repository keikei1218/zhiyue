"""S5-2：NO_SHOW worker 调度层（独立进程，不依赖 Uvicorn）。

职责边界：
- ``app/services/no_show_service.py`` 负责单条预约的业务事务；
- 本模块只负责：运行配置、本地历史数据隔离作用域、候选扫描、单实例互斥、
  批次统计与结构化日志、健康状态文件；
- ``scripts/run_no_show_worker.py`` 是唯一启动入口，可独立启停 / 重启，
  与 FastAPI 进程互不影响；后续云服务器可直接用 systemd 托管同一入口。

单实例互斥采用 MySQL advisory lock（GET_LOCK / RELEASE_LOCK）：
- 锁绑定在 worker 独占持有的一条 Connection 上，连接断开时 MySQL 自动释放，
  不存在「进程崩溃后锁永久残留」；
- 每轮扫描后用 ``IS_USED_LOCK = CONNECTION_ID()`` 复核锁仍属于本连接，
  若连接已失效则立即退出（fail-closed），避免误判单实例状态。

development/test 的作用域（``backend/no_show_dev_scope.json``）：
- 按精确 booking ID 隔离 S4-5 的 15 条历史测试预约（含 11132）；
- worker 上线水位与 S52T_ 测试标识白名单，避免 447 条 S4-2 seed 历史预约被追溯结算；
- **production 不加载该文件**（返回空作用域），绝不继承本地测试排除名单。
"""
from __future__ import annotations

import json
import logging
import os
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable

from sqlalchemy import or_, select, text
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from app.core.time_utils import format_shanghai, now_shanghai
from app.models.booking import Booking
from app.models.booking_status import BOOKING_STATUS_PENDING_CHECKIN
from app.services.no_show_service import (
    NO_SHOW_GRACE_MINUTES,
    OUTCOME_ERROR,
    NoShowResult,
    settle_no_show,
)

logger = logging.getLogger("no_show.worker")

BACKEND_DIR = Path(__file__).resolve().parents[2]
DEFAULT_SCOPE_FILE = BACKEND_DIR / "no_show_dev_scope.json"
DEFAULT_STATUS_FILE = BACKEND_DIR / ".no_show_worker_status.json"
DEFAULT_ADVISORY_LOCK_NAME = "zhiyue:no_show_worker"

ENV_DEVELOPMENT = "development"
ENV_TEST = "test"
ENV_PRODUCTION = "production"
KNOWN_APP_ENVS = frozenset({ENV_DEVELOPMENT, ENV_TEST, ENV_PRODUCTION})
LOCAL_SCOPE_ENVS = frozenset({ENV_DEVELOPMENT, ENV_TEST})

# worker 退出码
EXIT_OK = 0
EXIT_CONFIG_ERROR = 2
EXIT_LOCK_BUSY = 3
EXIT_LOCK_LOST = 4
EXIT_RUNTIME_ERROR = 5


class ScopeConfigError(RuntimeError):
    """本地隔离作用域配置非法 / 缺失（fail-closed，worker 拒绝启动）。"""


@dataclass(frozen=True)
class WorkerScope:
    """development/test 的历史数据隔离作用域；production 恒为空。"""

    excluded_booking_ids: frozenset[int] = frozenset()
    min_start_at: datetime | None = None
    allowed_booking_no_prefixes: tuple[str, ...] = ()


PRODUCTION_SCOPE = WorkerScope()


def load_worker_scope(app_env: str, *, scope_file: Path | None = None) -> WorkerScope:
    """按应用环境加载隔离作用域。

    - 未知环境：直接抛错（fail-closed，不扫描全库）；
    - ``production``：返回空作用域，**不读取、不继承**本地排除名单；
    - ``development`` / ``test``：读取本地 JSON，校验结构后才生效。
    """
    if app_env not in KNOWN_APP_ENVS:
        raise ScopeConfigError(f"未知 APP_ENV={app_env!r}，worker 拒绝启动（fail-closed）")
    if app_env == ENV_PRODUCTION:
        return PRODUCTION_SCOPE

    path = scope_file or DEFAULT_SCOPE_FILE
    if not path.exists():
        raise ScopeConfigError(
            f"本地隔离配置缺失：{path}；worker 拒绝全库扫描（fail-closed）。"
            "请复制同目录 no_show_dev_scope.example.json 为本机配置后按实际数据填写。"
        )
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ScopeConfigError(f"本地隔离配置无法解析：{path} ({type(exc).__name__})") from exc

    applies = raw.get("applies_to_envs")
    if not isinstance(applies, list) or app_env not in applies:
        raise ScopeConfigError("本地隔离配置未声明当前环境，拒绝加载")

    ids = raw.get("excluded_booking_ids")
    if not isinstance(ids, list) or not ids or not all(
        isinstance(x, int) and not isinstance(x, bool) and x > 0 for x in ids
    ):
        raise ScopeConfigError("excluded_booking_ids 必须是非空正整数列表")

    prefixes = raw.get("allowed_booking_no_prefixes", [])
    if not isinstance(prefixes, list) or not all(isinstance(p, str) and p for p in prefixes):
        raise ScopeConfigError("allowed_booking_no_prefixes 必须是非空字符串列表")

    min_start_at = None
    raw_min = raw.get("min_start_at")
    if raw_min:
        try:
            min_start_at = datetime.fromisoformat(raw_min)
        except ValueError as exc:
            raise ScopeConfigError("min_start_at 不是合法 ISO 时间") from exc

    return WorkerScope(
        excluded_booking_ids=frozenset(ids),
        min_start_at=min_start_at,
        allowed_booking_no_prefixes=tuple(prefixes),
    )


@dataclass(frozen=True)
class NoShowWorkerConfig:
    """worker 运行配置（全部可由环境变量 / CLI 覆盖）。"""

    app_env: str
    scope: WorkerScope
    interval_seconds: float = 60.0
    batch_size: int = 50
    lock_name: str = DEFAULT_ADVISORY_LOCK_NAME
    # 定向处理（--booking-id）：仅处理指定 ID，仍遵守精确排除名单。
    candidate_booking_ids: frozenset[int] | None = None
    min_start_at_override: datetime | None = None


def build_worker_config(
    *,
    app_env: str | None = None,
    interval_seconds: float | None = None,
    batch_size: int | None = None,
    candidate_booking_ids: set[int] | frozenset[int] | None = None,
    min_start_at: datetime | None = None,
    lock_name: str | None = None,
    scope_file: Path | None = None,
) -> NoShowWorkerConfig:
    env = app_env or settings.app_env

    def _env_float(name: str, default: float) -> float:
        try:
            return max(0.0, float(os.getenv(name, str(default))))
        except ValueError:
            return default

    def _env_int(name: str, default: int) -> int:
        try:
            return max(1, min(500, int(os.getenv(name, str(default)))))
        except ValueError:
            return default

    return NoShowWorkerConfig(
        app_env=env,
        scope=load_worker_scope(env, scope_file=scope_file),
        interval_seconds=_env_float("NO_SHOW_SCAN_INTERVAL_SECONDS", 60.0)
        if interval_seconds is None else max(0.0, float(interval_seconds)),
        batch_size=_env_int("NO_SHOW_BATCH_SIZE", 50)
        if batch_size is None else max(1, min(500, int(batch_size))),
        lock_name=lock_name or os.getenv("NO_SHOW_ADVISORY_LOCK_NAME", DEFAULT_ADVISORY_LOCK_NAME),
        candidate_booking_ids=frozenset(candidate_booking_ids) if candidate_booking_ids else None,
        min_start_at_override=min_start_at,
    )


def find_candidates(
    db: Session,
    *,
    config: NoShowWorkerConfig,
    now: datetime,
    limit: int | None = None,
) -> list[int]:
    """查询本轮 NO_SHOW 候选 booking ID（只读、当前读由业务事务负责）。

    必要条件：PENDING_CHECKIN + check_in_at IS NULL + 严格超过 start+20min。
    隔离条件：精确排除 ID（始终生效）；非定向模式下叠加上线水位与 S52T_ 白名单。
    """
    deadline = now - timedelta(minutes=NO_SHOW_GRACE_MINUTES)
    stmt = select(Booking.id).where(
        Booking.status == BOOKING_STATUS_PENDING_CHECKIN,
        Booking.check_in_at.is_(None),
        Booking.start_at < deadline,  # 严格小于 == now 严格晚于 start+20min
    )

    if config.scope.excluded_booking_ids:
        stmt = stmt.where(Booking.id.not_in(sorted(config.scope.excluded_booking_ids)))

    targeted = config.candidate_booking_ids is not None
    if targeted:
        stmt = stmt.where(Booking.id.in_(sorted(config.candidate_booking_ids or ())))
    else:
        effective_min = config.min_start_at_override or config.scope.min_start_at
        if effective_min is not None:
            stmt = stmt.where(Booking.start_at >= effective_min)
        if config.scope.allowed_booking_no_prefixes:
            stmt = stmt.where(
                or_(
                    *[
                        Booking.booking_no.like(f"{p}%")
                        for p in config.scope.allowed_booking_no_prefixes
                    ]
                )
            )

    return list(
        db.scalars(
            stmt.order_by(Booking.start_at.asc(), Booking.id.asc()).limit(
                limit if limit is not None else config.batch_size
            )
        )
    )


@dataclass
class ScanStats:
    """单轮扫描统计（结构化日志 / 状态文件共用）。"""

    scan_no: int = 0
    candidates: int = 0
    settled: int = 0
    skipped: int = 0
    failed: int = 0
    skipped_by_reason: dict[str, int] = field(default_factory=dict)
    settled_ids: list[int] = field(default_factory=list)
    failed_ids: list[int] = field(default_factory=list)
    started_at: str = ""
    finished_at: str = ""
    ok: bool = True

    def as_dict(self) -> dict:
        return asdict(self)


def scan_once(
    session_factory: sessionmaker[Session],
    config: NoShowWorkerConfig,
    *,
    now: datetime | None = None,
    scan_no: int = 1,
) -> ScanStats:
    """执行一轮扫描；每条预约使用独立 Session / 独立事务，单条失败不阻断其他。"""
    current = now or now_shanghai()
    stats = ScanStats(scan_no=scan_no, started_at=format_shanghai(current))

    probe = session_factory()
    try:
        candidate_ids = find_candidates(probe, config=config, now=current)
    finally:
        probe.close()
    stats.candidates = len(candidate_ids)

    for booking_id in candidate_ids:
        session = session_factory()
        try:
            result: NoShowResult = settle_no_show(session, booking_id, now=current)
        except Exception as exc:  # noqa: BLE001 - 单条异常不阻断批次
            result = NoShowResult(booking_id, OUTCOME_ERROR, type(exc).__name__)
        finally:
            session.close()

        if result.settled:
            stats.settled += 1
            stats.settled_ids.append(booking_id)
        elif result.skipped:
            stats.skipped += 1
            stats.skipped_by_reason[result.outcome] = stats.skipped_by_reason.get(result.outcome, 0) + 1
        else:
            stats.failed += 1
            stats.failed_ids.append(booking_id)
            stats.ok = False
            _log(
                "booking_failed", booking_id=booking_id, reason=result.detail,
                app_env=config.app_env, scan_no=scan_no,
            )

    stats.finished_at = format_shanghai(now_shanghai())
    return stats


# --------------------------------------------------------------------------
# 单实例互斥 / 结构化日志 / 状态文件
# --------------------------------------------------------------------------
def _log(event: str, **fields) -> None:
    payload = {
        "ts": format_shanghai(now_shanghai()),
        "event": event,
        **fields,
    }
    # 只输出 ID / 计数 / 原因；绝不输出 QR token、口令、JWT Secret、数据库密码。
    logger.info(json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str))


def acquire_single_instance_lock(conn: Connection, lock_name: str, *, timeout: int = 0) -> bool:
    """在独占连接上获取 MySQL advisory lock（非阻塞）。"""
    value = conn.execute(
        text("SELECT GET_LOCK(:name, :timeout)"), {"name": lock_name, "timeout": timeout}
    ).scalar()
    return value == 1


def release_single_instance_lock(conn: Connection, lock_name: str) -> None:
    try:
        conn.execute(text("SELECT RELEASE_LOCK(:name)"), {"name": lock_name}).scalar()
    except Exception:  # noqa: BLE001 - 连接已断开时 MySQL 自动释放锁
        pass


def lock_still_held(conn: Connection, lock_name: str) -> bool:
    """复核锁仍由本连接持有；连接断开后 IS_USED_LOCK 会返回 NULL。"""
    try:
        row = conn.execute(
            text("SELECT IS_USED_LOCK(:name), CONNECTION_ID()"), {"name": lock_name}
        ).first()
    except Exception:  # noqa: BLE001
        return False
    return row is not None and row[0] is not None and row[0] == row[1]


def _write_status(path: Path | None, payload: dict) -> None:
    if path is None:
        return
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(path)
    except OSError as exc:  # noqa: BLE001 - 状态文件失败不影响业务事务
        _log("status_write_failed", error_type=type(exc).__name__)


def run_worker(
    *,
    engine: Engine,
    session_factory: sessionmaker[Session],
    config: NoShowWorkerConfig,
    max_scans: int = 0,
    status_file: Path | None = DEFAULT_STATUS_FILE,
    worker_id: str = "no-show-1",
    now_fn: Callable[[], datetime] = now_shanghai,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> int:
    """运行独立 worker 主循环；返回退出码（0=正常）。

    0 = 正常停止 / 达到 max_scans；2 = 配置错误；3 = 已有 worker 持锁；
    4 = 锁连接失效；5 = 运行期异常。
    """
    started_at = format_shanghai(now_fn())
    exit_code = EXIT_OK
    exit_reason = "completed"
    totals = {"scans": 0, "settled": 0, "skipped": 0, "failed": 0}
    last_success_at: str | None = None

    def status(health: str, **extra) -> dict:
        base = {
            "worker": "no_show",
            "worker_id": worker_id,
            "pid": os.getpid(),
            "app_env": config.app_env,
            "started_at": started_at,
            "updated_at": format_shanghai(now_fn()),
            "health": health,
            "interval_seconds": config.interval_seconds,
            "batch_size": config.batch_size,
            "last_success_scan_at": last_success_at,
            **totals,
        }
        base.update(extra)
        return base

    try:
        # 独占连接持有 advisory lock，连接生命周期 = worker 生命周期。
        with engine.connect() as lock_conn:
            lock_conn.exec_driver_sql("SELECT 1")
            locked = acquire_single_instance_lock(lock_conn, config.lock_name)
            if not locked:
                _log("worker_lock_busy", worker_id=worker_id, app_env=config.app_env)
                exit_code, exit_reason = EXIT_LOCK_BUSY, "another_worker_holds_lock"
            else:
                _log(
                    "worker_started", worker_id=worker_id, app_env=config.app_env,
                    interval_seconds=config.interval_seconds, batch_size=config.batch_size,
                    excluded_ids=len(config.scope.excluded_booking_ids),
                )
                _write_status(status_file, status("running"))

                try:
                    scan_no = 0
                    while True:
                        scan_no += 1
                        if not lock_still_held(lock_conn, config.lock_name):
                            _log("worker_lock_lost", worker_id=worker_id, scan_no=scan_no)
                            exit_code, exit_reason = EXIT_LOCK_LOST, "advisory_lock_lost"
                            break

                        stats = scan_once(session_factory, config, now=now_fn(), scan_no=scan_no)
                        totals["scans"] = scan_no
                        totals["settled"] += stats.settled
                        totals["skipped"] += stats.skipped
                        totals["failed"] += stats.failed
                        if stats.ok:
                            last_success_at = stats.finished_at

                        _log(
                            "scan_finished", worker_id=worker_id, app_env=config.app_env,
                            **stats.as_dict(),
                        )
                        _write_status(
                            status_file,
                            status("running", last_scan=stats.as_dict(), exit_reason="running"),
                        )

                        if max_scans and scan_no >= max_scans:
                            exit_reason = "max_scans_reached"
                            break
                        if config.interval_seconds > 0:
                            sleep_fn(config.interval_seconds)
                except KeyboardInterrupt:
                    exit_reason = "interrupted"
                except Exception as exc:  # noqa: BLE001
                    exit_code, exit_reason = EXIT_RUNTIME_ERROR, type(exc).__name__
                    _log("worker_error", worker_id=worker_id, error_type=type(exc).__name__)
                finally:
                    release_single_instance_lock(lock_conn, config.lock_name)
    except ScopeConfigError:
        raise
    except Exception as exc:  # noqa: BLE001
        exit_code, exit_reason = EXIT_RUNTIME_ERROR, type(exc).__name__
        _log("worker_error", worker_id=worker_id, error_type=type(exc).__name__)

    _log(
        "worker_stopped", worker_id=worker_id, app_env=config.app_env,
        exit_code=exit_code, exit_reason=exit_reason, **totals,
    )
    _write_status(
        status_file,
        status("stopped", exit_code=exit_code, exit_reason=exit_reason),
    )
    return exit_code
