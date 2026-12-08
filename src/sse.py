"""Поток статусов и результата одной команды по HTTP."""

from collections.abc import Iterator
from http import HTTPStatus

from bottle import response

from src.config import Settings
from src.events import encode_event, event_media_type
from src.schema import Record
from src.security import auth_error, xml_content_type
from src.sqlite_store import SqliteStorage
from src.xml_codec import encode_response


poll_interval = 0.25
heartbeat = b": waiting\n\n"


class CommandEvents:
    """Отправляет события с сервера до сохранения записи Reply."""

    def __init__(
        self, storage: SqliteStorage, settings: Settings, stop: object,
    ) -> None:
        """Сохранить доступ к состоянию задач и сигнал остановки."""
        self.storage = storage
        self.settings = settings
        self.stop = stop

    def _snapshot(self, command_id: int) -> tuple[str, Record | None]:
        """Прочитать состояние запуска и последний результат команды."""
        with self.storage.lock:
            replies = self.storage.query("reply", {"command": command_id})
            if replies:
                return replies[-1]["status"], replies[-1]
            row = self.storage.inspect("command", command_id)
            return ("running" if row["spawned"] else "queued"), None

    def stream(self, command_id: int) -> Iterator[bytes]:
        """Сообщать изменения состояния и завершить поток после результата."""
        previous = None
        while True:
            with self.storage.lock:
                if self.stop.is_set():
                    return
                status, reply = self._snapshot(command_id)
            if status != previous:
                yield encode_event("status", {
                    "command": command_id, "status": status,
                })
                previous = status
            else:
                yield heartbeat
            if reply is not None:
                yield encode_event("result", reply)
                return
            self.stop.wait(poll_interval)

    def open(self, command_id: int) -> bytes | Iterator[bytes]:
        """Проверить авторизацию и открыть SSE для существующей команды."""
        denied = auth_error(self.settings)
        if denied is not None:
            return denied
        try:
            self.storage.inspect("command", command_id)
        except ValueError as error:
            response.status = HTTPStatus.NOT_FOUND.value
            response.content_type = xml_content_type
            return encode_response({"ok": False, "error": str(error)})
        response.content_type = event_media_type + "; charset=utf-8"
        response.set_header("Cache-Control", "no-store")
        return self.stream(command_id)
