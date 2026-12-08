"""Показать три задачи через HTTP и сохранить полученные QR-коды."""

import argparse
from pathlib import Path

from src.client import ApiClient, configured_client
from src.config import load_settings
from src.schema import Record


examples = ("MIREA 2026", "https://www.mirea.ru", "Пример QR на кириллице")
stage_one = 1
output = Path("output")


def example_commands(participant: int) -> list[Record]:
    """Подготовить текст, ссылку и строку на кириллице."""
    return [
        {"participant": participant, "parameter": text,
         "description": text, "tags": "demo"}
        for text in examples
    ]


def run_stage_one(client: ApiClient, commands: list[Record]) -> list[Record]:
    """Показать принятие трёх задач, затем прочитать сохранённые результаты."""
    accepted = []
    for data in commands:
        command = client.command_insert(data)
        accepted.append(command["id"])
        print(f"ACCEPTED id={command['id']} spawned={command['spawned']}")
    return [client.wait_for_reply(command_id) for command_id in accepted]


def save_results(stage: int, replies: list[Record]) -> None:
    """Показать статус каждой задачи и записать успешные SVG."""
    output.mkdir(exist_ok=True)
    failed = []
    for index, reply in enumerate(replies, start=1):
        if reply["status"] != "success":
            failed.append(f"id={reply['command']}: {reply['exception']}")
            continue
        path = output / f"stage-{stage}-{index}.svg"
        path.write_text(reply["response"], encoding="utf-8")
        print(f"RESULT id={reply['command']} {reply['status']} {path}")
    if failed:
        raise SystemExit("\n".join(failed))


def main() -> None:
    """Запустить демонстрацию очереди."""
    parser = argparse.ArgumentParser(description="Демонстрация практической 3")
    parser.add_argument("--config", default="config.ini")
    parser.add_argument("--stage", type=int, choices=(stage_one,),
                        default=stage_one)
    args = parser.parse_args()
    client = configured_client(load_settings(args.config))
    participant = client.participant_insert({
        "ip": "127.0.0.1", "locale": "ru-RU", "user_agent": "Practice3",
    })
    commands = example_commands(participant["id"])
    replies = run_stage_one(client, commands)
    save_results(args.stage, replies)


if __name__ == "__main__":
    main()
