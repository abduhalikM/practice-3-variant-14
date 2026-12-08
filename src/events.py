"""Формат сообщений Server-Sent Events для статусов и результата."""

import json
import time
from collections.abc import Iterator
from typing import BinaryIO

from src.schema import Record


events_path = "/api/command-events/"
event_media_type = "text/event-stream"


def encode_event(event: str, data: Record) -> bytes:
    """Записать имя события и JSON, завершая сообщение пустой строкой."""
    payload = json.dumps(data, ensure_ascii=False)
    return f"event: {event}\ndata: {payload}\n\n".encode("utf-8")


def read_events(
    stream: BinaryIO, deadline: float,
) -> Iterator[tuple[str, Record]]:
    """Прочитать SSE, игнорируя служебные строки и пустые сообщения."""
    event = "message"
    parts = []
    for raw in stream:
        if time.monotonic() >= deadline:
            raise TimeoutError("Не получен результат задачи")
        line = raw.decode("utf-8").rstrip("\r\n")
        if not line:
            if parts:
                yield event, json.loads("\n".join(parts))
            event, parts = "message", []
            continue
        field, _, value = line.partition(":")
        if field == "event":
            event = value.removeprefix(" ")
        if field == "data":
            parts.append(value.removeprefix(" "))
