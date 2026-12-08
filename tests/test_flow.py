"""Проверка очереди SQLite, отдельного процесса и потока SSE."""

import asyncio
import multiprocessing
import threading
import time
import unittest
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import Request, urlopen
from wsgiref.simple_server import make_server

from src.client import ApiClient
from src.config import Settings
from src.demo import example_commands
from src.events import events_path, read_events
from src.qr import generate_svg
from src.server import QuietHandler, ThreadedServer, create_application
from src.sqlite_store import SqliteStorage
from src.worker import run_worker


worker_interval = 0.1
test_timeout = 15
queued = 0
backdated = 0


@contextmanager
def application():
    """Поднять HTTP API с временной SQLite и управляемым стартом worker."""
    with TemporaryDirectory() as directory:
        settings = Settings(directory=Path(directory))
        storage = SqliteStorage(settings.directory / "jobs.sqlite3")
        stop = multiprocessing.Event()
        app = create_application(storage, settings, stop)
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

    def test_queue_and_sse(self) -> None:
        """Проверить приём без генерации, порядок, SVG и асинхронный ответ."""
        with application() as (client, worker):
            user = client.participant_insert({
                "ip": "127.0.0.1", "locale": "ru-RU", "user_agent": "Test",
            })
            data = example_commands(user["id"])
            jobs = [client.command_insert(item) for item in data]
            for job in jobs:
                self.assertEqual(job["spawned"], queued)
                self.assertEqual(client.reply_query(job["id"]), [])
            stream_result = self.wait_on_stream(client, jobs[0]["id"], worker)
            replies = [client.wait_for_reply(job["id"]) for job in jobs]
            self.assertEqual(stream_result, replies[0])
            self.assertEqual(
                [item["id"] for item in replies],
                sorted(item["id"] for item in replies),
            )
            for item, reply in zip(data, replies):
                self.assertEqual(reply["status"], "success")
                self.assertEqual(
                    reply["response"], generate_svg(item["parameter"]),
                )
            self.check_async_client(client, data[0])

    def wait_on_stream(
        self, client: ApiClient, command_id: int,
        worker: multiprocessing.Process,
    ) -> dict:
        """Получить queued, затем result по одному соединению."""
        request = Request(
            client.base_url + events_path + str(command_id),
            headers={"Authorization": client.authorization},
        )
        with urlopen(request, timeout=test_timeout) as stream:
            self.assertEqual(
                stream.headers.get_content_type(), "text/event-stream",
            )
            events = read_events(stream, time.monotonic() + test_timeout)
            self.assertEqual(next(events), ("status", {
                "command": command_id, "status": "queued",
            }))
            worker.start()
            for name, result in events:
                if name == "result":
                    return result
        self.fail("Поток закрылся до события result")

    def check_async_client(self, client: ApiClient, sample: dict) -> None:
        """Проверить async-клиент и позднюю запись со старым временем."""
        statuses = []
        data = dict(sample, created=backdated)
        result = asyncio.run(client.command_execute(
            data, timeout=test_timeout, on_status=statuses.append,
        ))
        self.assertIn("success", [item["status"] for item in statuses])
        self.assertEqual(result["response"], generate_svg(data["parameter"]))
        self.assertEqual(client.reply_query(result["command"]), [result])
