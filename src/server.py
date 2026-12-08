"""Запуск HTTP API и отдельного процесса обработки очереди."""

import argparse
import multiprocessing
import os
from socketserver import ThreadingMixIn
from wsgiref.simple_server import WSGIRequestHandler, WSGIServer, make_server

from bottle import Bottle

from src.api import ApiHandlers
from src.config import Settings, load_settings, positive_seconds
from src.events import events_path
from src.security import http_error, protect
from src.sqlite_store import SqliteStorage
from src.sse import CommandEvents
from src.worker import run_worker


default_interval = 2.0
shutdown_extra = 3.0


class ThreadedServer(ThreadingMixIn, WSGIServer):
    """Обслуживает несколько HTTP-запросов одновременно."""

    daemon_threads = True


class QuietHandler(WSGIRequestHandler):
    """Оставляет в stdout журнал вычислений."""

    def log_message(self, format: str, *args: object) -> None:
        """Подавить стандартный журнал WSGI-сервера."""


def create_application(
    storage: SqliteStorage, settings: Settings, stop: object,
) -> Bottle:
    """Зарегистрировать XML-маршруты и маршрут потока статусов."""
    handlers = ApiHandlers(storage)
    app = Bottle()
    for method, path, callback in handlers.routes():
        app.route(path, method=method, callback=protect(callback, settings))
    events = CommandEvents(storage, settings, stop)
    app.get(events_path + "<command_id:int>", callback=events.open)
    for status in (404, 405, 500):
        app.error(status)(http_error)
    return app


def serve(settings: Settings, interval: float) -> None:
    """Открыть HTTP-сервер и запустить один отдельный процесс вычислений."""
    storage = SqliteStorage(settings.directory / "jobs.sqlite3")
    stop = multiprocessing.Event()
    worker = multiprocessing.Process(
        target=run_worker, args=(settings, interval, stop), name="qr-worker",
    )
    try:
        app = create_application(storage, settings, stop)
        with make_server(settings.host, settings.port, app,
                         ThreadedServer, QuietHandler) as server:
            address = f"{settings.host}:{server.server_port}"
            print(f"[pid={os.getpid()}] API http://{address}", flush=True)
            worker.start()
            try:
                server.serve_forever()
            finally:
                stop.set()
                worker.join(settings.timeout + shutdown_extra)
                if worker.is_alive():
                    worker.terminate()
                    worker.join()
                worker.close()
    finally:
        storage.close()


def main() -> None:
    """Прочитать N из аргумента --interval и запустить приложение."""
    parser = argparse.ArgumentParser(description="Асинхронный QR API")
    parser.add_argument("--config", default="config.ini")
    parser.add_argument("-n", "--interval", type=positive_seconds,
                        default=default_interval, help="N: пауза в секундах")
    args = parser.parse_args()
    try:
        serve(load_settings(args.config), args.interval)
    except KeyboardInterrupt:
        print("API_STOPPED", flush=True)


if __name__ == "__main__":
    main()
