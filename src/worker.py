"""Отдельный процесс очереди вычислений и его журнал в stdout."""

import os
import signal
import subprocess
import sys
import time
from pathlib import Path

from src.config import Settings
from src.schema import Record
from src.sqlite_store import SqliteStorage


initial_check = -1
successful_exit = 0
milliseconds = 1000
project_root = Path(__file__).resolve().parent.parent


def log_step(stage: str, command_id: int) -> None:
    """Записать этап обработки и ID задачи в стандартный вывод."""
    print(f"[pid={os.getpid()}] {stage} command={command_id}", flush=True)


def generate(text: str, timeout: float) -> str:
    """Передать текст CLI через stdin и получить SVG через stdout."""
    result = subprocess.run(
        [sys.executable, "-B", "-m", "src.cli"], input=text,
        capture_output=True, encoding="utf-8", timeout=timeout,
        cwd=project_root,
    )
    if result.returncode != successful_exit:
        raise ValueError(result.stderr.strip() or "Ошибка генератора")
    return result.stdout


def execute(storage: SqliteStorage, command: Record, timeout: float) -> None:
    """Запустить CLI для одной команды и сохранить запись Reply."""
    command_id = command["id"]
    started = time.monotonic()
    storage.mark_spawned(command_id)
    log_step("RUNNING", command_id)
    reply = {
        "command": command_id, "status": "success", "exception": "",
        "cache_hit": 0, "response": "",
    }
    try:
        reply["response"] = generate(command["parameter"], timeout)
        log_step("CLI_OK", command_id)
    except (ValueError, OSError, subprocess.TimeoutExpired) as error:
        reply.update(status="failed", exception=str(error))
        log_step("CLI_ERROR", command_id)
    reply["duration"] = int((time.monotonic() - started) * milliseconds)
    storage.insert("reply", reply)
    log_step("REPLY_SAVED", command_id)


def run_worker(settings: Settings, interval: float, stop: object) -> None:
    """Обрабатывать партии по рис. 28 и ждать N секунд при пустой очереди."""
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    storage = SqliteStorage(settings.directory / "jobs.sqlite3")
    last_check = initial_check
    print(f"[pid={os.getpid()}] WORKER_STARTED N={interval:g}s", flush=True)
    try:
        while not stop.is_set():
            batch = storage.pending(last_check)
            if not batch:
                stop.wait(interval)
                continue
            execution_started = int(storage.clock())
            print(f"[pid={os.getpid()}] BATCH size={len(batch)}", flush=True)
            for command in batch:
                if stop.is_set():
                    break
                execute(storage, command, settings.timeout)
            last_check = execution_started
    finally:
        storage.close()
        print(f"[pid={os.getpid()}] WORKER_STOPPED", flush=True)
