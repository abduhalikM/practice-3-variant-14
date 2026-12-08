# Практическая №3 — вариант 14

HTTP API на Bottle принимает задачи на генерацию QR-кодов в SVG.
Команды и ответы хранятся в SQLite.

Открой два терминала PowerShell в папке проекта.

## Этап 1 — отдельный процесс

В первом терминале запусти сервер и оставь его работать.

```powershell
.venv\Scripts\python.exe -B -m src.server --interval 2
```

Во втором терминале отправь три задачи.

```powershell
.venv\Scripts\python.exe -B -m src.demo --stage 1
```

Покажи `ACCEPTED` во втором терминале, разные PID у `QUEUED` и `RUNNING`
в первом и три файла `stage-1-*.svg` в папке `output`.

## Этап 2 — клиент с SSE

С тем же сервером во втором терминале запусти клиент с SSE.

```powershell
.venv\Scripts\python.exe -B -m src.demo --stage 2
```

Покажи строки `SSE ... status=...` и три файла `stage-2-*.svg` в `output`.

## Настройка и проверка

Для первого запуска нужен Python 3.11 или новее.

```powershell
py -3 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
```

В `config.ini` задаются адрес API (`127.0.0.1:8082`), демонстрационные
логин и пароль, каталог базы (`data`) и тайм-аут генератора.
`--interval` задаёт задержку в секундах при пустой очереди.
`run.bat --interval 2` также запускает сервер.

```powershell
.venv\Scripts\python.exe -B -m src.checks
.venv\Scripts\python.exe -B -m unittest discover -s tests -v
```
