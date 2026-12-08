# PC-Agent Core

PC-Agent Core читает показатели Windows по запросу. Один снимок включает CPU, RAM, поддерживаемые метрики NVIDIA, заполнение фиксированных томов и число процессов. Формат JSON v1 содержит единицы измерения, статус доступности и источник каждого показания.

## Установка из локального wheel

Используйте отдельное окружение CPython 3.14 на Windows. Выполните команды из папки с wheel.

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install '.\pc_agent_core-0.1.0-py3-none-any.whl'
```

Из корня исходников Core можно установить пакет командой `python -m pip install .` в активном виртуальном окружении.

## Синтетический пример

Пример читается прямо из установленного пакета, без обращения к датчикам.

```powershell
.\.venv\Scripts\python.exe -c "from importlib.resources import files; print(files('pc_agent_core').joinpath('examples', 'core-snapshot-v1.json').read_text(encoding='utf-8'))"
```

Для реального снимка используйте `pc_agent_core.collect_snapshot_json()`. Схема доступна в ресурсе `snapshot-v1.schema.json`.

## MCP

Чтобы подключить локальный MCP, установите тот же wheel с дополнением `[mcp]`.

```powershell
.\.venv\Scripts\python.exe -m pip install '.\pc_agent_core-0.1.0-py3-none-any.whl[mcp]'
```

MCP-клиент запускает Python из этого окружения с аргументами `-m pc_agent_core.mcp_server`. Инструмент `get_system_snapshot` возвращает снимок по запросу. После закрытия ввода процесс завершается.

## Лицензия

PC-Agent Core распространяется по [лицензии MIT](LICENSE).
