"""S5-2：NO_SHOW worker 独立进程入口（不依赖 Uvicorn / WorkBuddy 会话）。

用法（在 backend 目录下，或直接双击项目根目录的 start_no_show_worker.bat）：
    .venv/Scripts/python.exe scripts/run_no_show_worker.py --once
    .venv/Scripts/python.exe scripts/run_no_show_worker.py --interval 60 --batch-size 50
    .venv/Scripts/python.exe scripts/run_no_show_worker.py --booking-id 12345 --once
    .venv/Scripts/python.exe scripts/run_no_show_worker.py --dry-run

环境变量（可选，CLI 优先）：
    NO_SHOW_SCAN_INTERVAL_SECONDS  扫描间隔秒数，默认 60
    NO_SHOW_BATCH_SIZE             每批候选上限，默认 50
    NO_SHOW_ADVISORY_LOCK_NAME     MySQL advisory lock 名称

日志文件：backend/logs/no_show_worker.log（只含 ID / 计数 / 原因，
不含 QR token、口令、JWT Secret、数据库密码）。
状态文件：backend/.no_show_worker_status.json（供 check_no_show_worker.ps1 读取）。

本入口与 FastAPI 完全解耦：可单独启动 / 停止 / 重启，停止 worker 不影响
Uvicorn；Uvicorn 停止也不会回滚已经 commit 的爽约事务。
后续部署到 Linux 时直接以 systemd ExecStart 指向本脚本即可，业务逻辑不在 BAT 里。
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import uuid
from datetime import datetime
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import settings  # noqa: E402
from app.core.database import get_engine, get_session_factory  # noqa: E402
from app.core.time_utils import format_shanghai, now_shanghai  # noqa: E402
from app.tasks.no_show import (  # noqa: E402
    DEFAULT_STATUS_FILE,
    EXIT_CONFIG_ERROR,
    ScopeConfigError,
    build_worker_config,
    find_candidates,
    run_worker,
)

PID_FILE = BACKEND_DIR / ".no_show_worker.pid"
LOG_FILE = BACKEND_DIR / "logs" / "no_show_worker.log"


class JsonLineFormatter(logging.Formatter):
    """所有输出都是单行 JSON，便于日志采集与结构化查询。"""

    def format(self, record: logging.LogRecord) -> str:
        if record.name == "no_show.worker":
            return record.getMessage()
        return json.dumps(
            {
                "ts": format_shanghai(now_shanghai()),
                "level": record.levelname,
                "logger": record.name,
                "message": record.getMessage(),
            },
            ensure_ascii=False,
            sort_keys=True,
        )


def setup_logging() -> None:
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    formatter = JsonLineFormatter()
    stream = logging.StreamHandler(sys.stdout)
    stream.setFormatter(formatter)
    file_handler = logging.FileHandler(LOG_FILE, mode="a", encoding="utf-8")
    file_handler.setFormatter(formatter)
    root.handlers.clear()
    root.addHandler(stream)
    root.addHandler(file_handler)


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="智约 NO_SHOW 自动爽约 worker（独立进程）")
    p.add_argument("--once", action="store_true", help="只扫描一轮后退出")
    p.add_argument("--max-scans", type=int, default=0, help="最多扫描轮数，0=持续运行")
    p.add_argument("--interval", type=float, default=None, help="扫描间隔秒数（默认读取环境变量/60）")
    p.add_argument("--batch-size", type=int, default=None, help="每批候选上限（默认 50）")
    p.add_argument("--booking-id", type=int, action="append", default=None,
                   help="定向处理指定 booking ID（可重复；仍遵守精确排除名单）")
    p.add_argument("--min-start-at", type=str, default=None,
                   help="上线水位 ISO 时间，覆盖本地隔离配置")
    p.add_argument("--scope-file", type=str, default=None, help="本地隔离配置路径")
    p.add_argument("--status-file", type=str, default=None, help="状态文件输出路径")
    p.add_argument("--worker-id", type=str, default=None, help="worker 实例标识")
    p.add_argument("--lock-name", type=str, default=None, help="MySQL advisory lock 名称")
    p.add_argument("--dry-run", action="store_true",
                   help="只列出候选 booking ID，不做任何业务写入")
    return p.parse_args()


def main() -> int:
    args = parse_args()
    setup_logging()
    worker_id = args.worker_id or f"no-show-{uuid.uuid4().hex[:8]}"
    min_start_at = None
    if args.min_start_at:
        try:
            min_start_at = datetime.fromisoformat(args.min_start_at)
        except ValueError:
            print(json.dumps({"event": "config_error", "detail": "min_start_at 非法"}, ensure_ascii=False))
            return EXIT_CONFIG_ERROR

    status_file = Path(args.status_file) if args.status_file else DEFAULT_STATUS_FILE
    scope_file = Path(args.scope_file) if args.scope_file else None
    max_scans = 1 if args.once else max(0, args.max_scans)

    try:
        config = build_worker_config(
            interval_seconds=args.interval,
            batch_size=args.batch_size,
            candidate_booking_ids=set(args.booking_id) if args.booking_id else None,
            min_start_at=min_start_at,
            lock_name=args.lock_name,
            scope_file=scope_file,
        )
    except ScopeConfigError as exc:
        print(json.dumps({"event": "config_error", "detail": str(exc)}, ensure_ascii=False))
        return EXIT_CONFIG_ERROR

    if args.dry_run:
        session = get_session_factory()()
        try:
            ids = find_candidates(session, config=config, now=now_shanghai())
        finally:
            session.close()
        print(json.dumps({
            "event": "dry_run",
            "app_env": config.app_env,
            "excluded_ids": len(config.scope.excluded_booking_ids),
            "candidate_count": len(ids),
            "candidate_booking_ids": ids,
        }, ensure_ascii=False, sort_keys=True))
        return 0

    PID_FILE.write_text(str(os.getpid()), encoding="ascii")
    try:
        code = run_worker(
            engine=get_engine(),
            session_factory=get_session_factory(),
            config=config,
            max_scans=max_scans,
            status_file=status_file,
            worker_id=worker_id,
        )
    finally:
        try:
            PID_FILE.unlink(missing_ok=True)
        except OSError:
            pass

    print(json.dumps({
        "event": "process_exit",
        "worker_id": worker_id,
        "app_env": config.app_env,
        "exit_code": code,
    }, ensure_ascii=False, sort_keys=True))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
