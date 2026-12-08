"""Проверка очереди SQLite, отдельного процесса."""

import multiprocessing
import threading
import unittest
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from wsgiref.simple_server import make_server

from src.client import ApiClient
from src.config import Settings
from src.demo import example_commands
from src.qr import generate_svg
from src.server import QuietHandler, ThreadedServer, create_application
from src.sqlite_store import SqliteStorage
from src.worker import run_worker


worker_interval = 0.1
test_timeout = 15
queued = 0


@contextmanager
def application():
    """Поднять HTTP API с временной SQLite и управляемым стартом worker."""
    with TemporaryDirectory() as directory:
        settings = Settings(directory=Path(directory))
        storage = SqliteStorage(settings.directory / "jobs.sqlite3")
        stop = multiprocessing.Event()
        app = create_application(storage, settings)
        with make_server(settings.host, 0, app, ThreadedServer,
                         QuietHandler) as server:
            thread = threading.Thread(target=server.serve_forever)
            thread.start()
            client = ApiClient(
                f"http://{settings.host}:{server.server_port}",
                settings.username, settings.password,
            )
            worker = multiprocessing.Process(
                target=run_worker, args=(settings, worker_interval, stop),
            )
            try:
                yield client, worker
            finally:
                stop.set()
                if worker.pid is not None:
                    worker.join(test_timeout)
                    if worker.is_alive():
                        worker.terminate()
                        worker.join()
                worker.close()
                server.shutdown()
                thread.join()
                storage.close()


class FlowTests(unittest.TestCase):
    """Сверяет изменения SQLite через публичные HTTP-методы."""

    def test_queue(self) -> None:
        """Проверить приём без генерации, порядок и три SVG."""
        with application() as (client, worker):
            user = client.participant_insert({
                "ip": "127.0.0.1", "locale": "ru-RU", "user_agent": "Test",
            })
            data = example_commands(user["id"])
            jobs = [client.command_insert(item) for item in data]
            for job in jobs:
                self.assertEqual(job["spawned"], queued)
                self.assertEqual(client.reply_query(job["id"]), [])
            worker.start()
            replies = [client.wait_for_reply(job["id"]) for job in jobs]
            self.assertEqual(
                [item["id"] for item in replies],
                sorted(item["id"] for item in replies),
            )
            for item, reply in zip(data, replies):
                self.assertEqual(reply["status"], "success")
                self.assertEqual(
                    reply["response"], generate_svg(item["parameter"]),
                )
