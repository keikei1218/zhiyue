"""stop_no_show_worker.bat 调用：强制终止后把状态文件标记为已停止。

worker 被 taskkill /F 终止时没有机会写最终状态，本脚本只更新**状态文件**，
不修改任何业务表、不回滚任何已提交事务。
"""
import json
import sys
from datetime import datetime
from pathlib import Path

STATUS_FILE = Path(__file__).resolve().parent / ".no_show_worker_status.json"


def main() -> int:
    if not STATUS_FILE.exists():
        return 0
    try:
        data = json.loads(STATUS_FILE.read_text(encoding="utf-8"))
        data["health"] = "stopped"
        data["exit_code"] = 0
        data["exit_reason"] = "stopped_by_operator"
        data["updated_at"] = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
        STATUS_FILE.write_text(
            json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    except (OSError, json.JSONDecodeError) as exc:
        print(f"[WARN] 状态文件更新失败：{type(exc).__name__}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
