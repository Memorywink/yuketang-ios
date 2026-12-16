"""iOS port of the Android Chaquopy bridge (app/src/main/python/android_entry.py).

Runs the upstream yuketang.py event loop inside a background thread, redirects
stdout/stderr into runner.log and keeps status.json in sync for the UI.
"""

import asyncio
import builtins
import datetime
import json
import os
import shutil
import sys
import threading
import traceback

_thread = None
_stop_requested = False
_home = None
_original_stdout = sys.stdout
_original_stderr = sys.stderr
_original_open = builtins.open

BUNDLE_DIR = os.path.dirname(os.path.abspath(__file__))
RUNTIME_FILES = ("config.json", "msyh.ttc")


def _stop_flag_path():
    return os.path.join(_home, "stop.flag") if _home else None


def _now():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class _LogWriter:
    def __init__(self, stream, log_path):
        self.stream = stream
        self.log_path = log_path

    def write(self, text):
        if not text:
            return len(text) if text is not None else 0
        try:
            if self.stream is not None:
                self.stream.write(text)
                self.stream.flush()
        except Exception:
            pass
        try:
            with _original_open(self.log_path, "a", encoding="utf-8") as f:
                f.write(text)
                f.flush()
        except Exception:
            pass
        return len(text)

    def flush(self):
        try:
            if self.stream is not None:
                self.stream.flush()
        except Exception:
            pass

    def isatty(self):
        return False


def _log(message):
    print(f"[{_now()}] {message}", flush=True)


def _write_status(state, message="", enabled_users=None):
    if not _home:
        return
    status_path = os.path.join(_home, "status.json")
    status = {}
    if os.path.exists(status_path):
        try:
            with _original_open(status_path, "r", encoding="utf-8") as f:
                status = json.load(f)
        except Exception:
            status = {}
    if state == "running" and not status.get("started_at"):
        status["started_at"] = _now()
    if state in {"stopped", "error"}:
        status["stopped_at"] = _now()
    status["state"] = state
    status["last_tick"] = _now()
    status["message"] = message
    if enabled_users is not None:
        status["enabled_users"] = enabled_users
    with _original_open(status_path, "w", encoding="utf-8") as f:
        json.dump(status, f, ensure_ascii=False, indent=2)


def _copy_if_missing(target_dir, name):
    target = os.path.join(target_dir, name)
    if os.path.exists(target):
        return
    source = os.path.join(BUNDLE_DIR, name)
    if os.path.exists(source):
        with _original_open(source, "rb") as src, _original_open(target, "wb") as dst:
            shutil.copyfileobj(src, dst)


def _ensure_dirs(home):
    for sub in ("data", "data/qr", "data/cookie", "data/token", "data/file"):
        os.makedirs(os.path.join(home, sub), exist_ok=True)


def prepare_home(app_files_dir):
    """Create (or reuse) the writable home directory and point the app at it."""
    global _home
    home = os.path.join(app_files_dir, "yuketang")
    os.makedirs(home, exist_ok=True)
    _ensure_dirs(home)
    for name in RUNTIME_FILES:
        _copy_if_missing(home, name)
    os.environ["YUKETANG_HOME"] = home
    os.environ["YUKETANG_DATA_DIR"] = os.path.join(home, "data")
    os.chdir(home)
    _home = home
    stop_flag = _stop_flag_path()
    if stop_flag and os.path.exists(stop_flag):
        try:
            os.remove(stop_flag)
        except Exception:
            pass
    return home


def install_log_capture():
    if _home:
        log_path = os.path.join(_home, "runner.log")
        sys.stdout = _LogWriter(_original_stdout, log_path)
        sys.stderr = _LogWriter(_original_stderr, log_path)


async def _run_forever():
    import yuketang as ykt_mod

    os.chdir(_home)
    ykts = [
        ykt_mod.yuketang(user, idx)
        for idx, user in enumerate(ykt_mod.users)
        if user.get("enabled", False)
    ]
    if not ykts:
        _write_status("stopped", "No enabled users", 0)
        _log("Runner did not start: no enabled users")
        _log("Runner 结束")
        return
    _write_status("running", "Runner started", len(ykts))
    _log(f"Runner started with {len(ykts)} enabled user(s)")
    sync_tasks = {}
    while not _stop_requested:
        _write_status("running", "Checking users", len(ykts))
        await ykt_mod._handle_ykt_round(ykts, sync_tasks)
        _write_status("running", "Sleeping", len(ykts))
        for _ in range(30):
            if _stop_requested:
                _write_status("stopped", "Stop requested", len(ykts))
                _log("Runner 结束")
                return
            await asyncio.sleep(1)
    _write_status("stopped", "Runner stopped", len(ykts))
    _log("Runner 结束")


def _runner():
    try:
        asyncio.run(_run_forever())
    except Exception as exc:
        _write_status("error", str(exc))
        _log("Runner crashed")
        traceback.print_exc()


def is_alive():
    return bool(_thread and _thread.is_alive())


def start():
    global _thread, _stop_requested
    if is_alive():
        _write_status("running", "Already running")
        return "already-running"
    install_log_capture()
    _stop_requested = False
    _write_status("starting", "Starting runner")
    _thread = threading.Thread(target=_runner, name="yuketang-runner", daemon=True)
    _thread.start()
    return "started"


def stop():
    global _stop_requested
    _stop_requested = True
    stop_flag = _stop_flag_path()
    if stop_flag:
        try:
            with _original_open(stop_flag, "w", encoding="utf-8") as f:
                f.write(_now())
        except Exception:
            pass
    _write_status("stopping", "Stop requested")
    return "stop-requested"
