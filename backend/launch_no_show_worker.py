"""以独立（脱离父进程）方式启动 NO_SHOW worker。

比 ``start ... cmd /k`` 更可靠：不要求交互式桌面 / 新控制台窗口，
在双击 BAT、PowerShell 非交互会话、CI、以及后续 Linux systemd 场景都能工作。
父进程（BAT / WorkBuddy 会话）退出后 worker 仍继续运行。

用法：
    python launch_no_show_worker.py                # 默认持续扫描
    python launch_no_show_worker.py --interval 30  # 透传参数给 worker 入口
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
SCRIPT = BACKEND_DIR / "scripts" / "run_no_show_worker.py"
LOG_FILE = BACKEND_DIR / "logs" / "no_show_worker_console.log"
PID_FILE = BACKEND_DIR / ".no_show_worker.pid"

from find_no_show_worker_pid import find_no_show_worker_pids  # noqa: E402


def main() -> int:
    existing = find_no_show_worker_pids()
    if existing:
        print(f"NO_SHOW worker 已在运行，PID={','.join(existing)}；不重复启动。")
        return 0
    if not SCRIPT.exists():
        print(f"[ERROR] worker 入口不存在：{SCRIPT}")
        return 1

    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    log = LOG_FILE.open("ab", buffering=0)
    kwargs = dict(
        cwd=str(BACKEND_DIR),
        stdin=subprocess.DEVNULL,
        stdout=log,
        stderr=subprocess.STDOUT,
        close_fds=True,
    )
    if os.name == "nt":
        # DETACHED_PROCESS + CREATE_NEW_PROCESS_GROUP：脱离父控制台，父进程退出后继续运行。
        kwargs["creationflags"] = (
            subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
        )
    else:
        kwargs["start_new_session"] = True

    try:
        proc = subprocess.Popen(
            [sys.executable, str(SCRIPT), *sys.argv[1:]], **kwargs
        )
    finally:
        log.close()

    PID_FILE.write_text(str(proc.pid), encoding="ascii")
    print(f"NO_SHOW worker 已作为独立进程启动，PID={proc.pid}")
    print(f"  控制台日志：{LOG_FILE}")
    print(f"  结构化日志：{BACKEND_DIR / 'logs' / 'no_show_worker.log'}")
    print(f"  状态文件  ：{BACKEND_DIR / '.no_show_worker_status.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
