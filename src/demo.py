"""Показать три задачи через HTTP и сохранить полученные QR-коды."""

import argparse
import asyncio
from pathlib import Path

from src.client import ApiClient, configured_client
from src.config import load_settings
from src.schema import Record


examples = ("MIREA 2026", "https://www.mirea.ru", "Пример QR на кириллице")
stage_one = 1
stage_two = 2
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


def show_status(data: Record) -> None:
    """Показать полученное SSE-событие о состоянии команды."""
    print(f"SSE command={data['command']} status={data['status']}", flush=True)


async def run_stage_two(
    client: ApiClient, commands: list[Record],
) -> list[Record]:
    """Асинхронно ждать результаты трёх команд по SSE."""
    jobs = [
        client.command_execute(data, on_status=show_status)
        for data in commands
    ]
    return await asyncio.gather(*jobs)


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
    """Запустить демонстрацию очереди или асинхронного клиента."""
    parser = argparse.ArgumentParser(description="Демонстрация практической 3")
    parser.add_argument("--config", default="config.ini")
    parser.add_argument("--stage", type=int, choices=(stage_one, stage_two),
                        default=stage_one)
    args = parser.parse_args()
    client = configured_client(load_settings(args.config))
    participant = client.participant_insert({
        "ip": "127.0.0.1", "locale": "ru-RU", "user_agent": "Practice3",
    })
    commands = example_commands(participant["id"])
    if args.stage == stage_one:
        replies = run_stage_one(client, commands)
    else:
        replies = asyncio.run(run_stage_two(client, commands))
    save_results(args.stage, replies)


if __name__ == "__main__":
    main()
