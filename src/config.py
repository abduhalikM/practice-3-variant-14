"""Настройки HTTP API, SQLite и запуска генератора."""

import argparse
import math
from configparser import ConfigParser
from dataclasses import dataclass
from pathlib import Path


minimum_port = 0
maximum_port = 65535
minimum_timeout = 0


@dataclass(frozen=True)
class Settings:
    """Адрес, авторизация, каталог SQLite и тайм-аут генератора."""

    host: str = "127.0.0.1"
    port: int = 8082
    username: str = "student"
    password: str = "qr-demo"
    directory: Path = Path("data")
    timeout: float = 15.0

    def __post_init__(self) -> None:
        """Отклонить непригодные настройки до открытия базы и сокета."""
        if not minimum_port <= self.port <= maximum_port:
            raise ValueError("Порт вне допустимого диапазона")
        if not self.username or ":" in self.username or not self.password:
            raise ValueError("Нужны логин без двоеточия и непустой пароль")
        if not math.isfinite(self.timeout) or self.timeout <= minimum_timeout:
            raise ValueError("Тайм-аут должен быть положительным")


def load_settings(path: str = "config.ini") -> Settings:
    """Загрузить конфигурацию относительно расположения INI-файла."""
    parser = ConfigParser(interpolation=None)
    if not parser.read(path, encoding="utf-8"):
        raise ValueError("Не найден файл конфигурации: " + path)
    directory = Path(path).resolve().parent / parser["storage"]["directory"]
    return Settings(
        host=parser["server"]["host"],
        port=parser.getint("server", "port"),
        username=parser["server"]["username"],
        password=parser["server"]["password"],
        directory=directory,
        timeout=parser.getfloat("tasks", "timeout"),
    )


def positive_seconds(raw: str) -> float:
    """Проверить, что интервал ожидания конечный и больше нуля."""
    seconds = float(raw)
    if not math.isfinite(seconds) or seconds <= minimum_timeout:
        raise argparse.ArgumentTypeError("Нужно положительное число секунд")
    return seconds
