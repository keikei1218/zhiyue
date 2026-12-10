# Locate ZhiYue NO_SHOW worker PIDs only (never matches uvicorn).
# Usage: python find_no_show_worker_pid.py
# Output: one PID per line; empty when no worker is running.
import subprocess


def find_no_show_worker_pids():
    ps_cmd = (
        "Get-CimInstance Win32_Process -Filter \"name='python.exe'\" | "
        "Where-Object { $_.CommandLine -like '*run_no_show_worker.py*' } | "
        "Select-Object -ExpandProperty ProcessId"
    )
    try:
        out = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_cmd],
            capture_output=True, text=True, encoding="utf-8", errors="ignore",
        )
    except Exception:
        return []
    return [line.strip() for line in out.stdout.splitlines() if line.strip().isdigit()]


if __name__ == "__main__":
    for pid in find_no_show_worker_pids():
        print(pid)
