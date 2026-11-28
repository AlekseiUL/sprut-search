"""Command-line interface shared by people and research agents."""

import argparse
import json
import os
import sys
from pathlib import Path

from .catalog import local_display
from .engine import Engine
from .search_tasks import TASKS


class UsageError(Exception):
    """Invalid command line; use sysexits' EX_USAGE (64)."""


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise UsageError(message)


def argument_parser():
    parser = Parser(prog="sprut-search", description="Исследование открытых научных источников")
    subcommands = parser.add_subparsers(dest="command", required=True)
    for name, summary in [
        ("research", "Ответ с проверяемыми фрагментами и ссылками"),
        ("search", "Поиск библиографических записей"),
        ("verify-claim", "Сверить одно утверждение с точным DOI"),
        ("check-quantity", "Локально сравнить величину из источника с величиной в ответе"),
        ("read-table", "Показать подписи таблиц или прочитать точную ячейку по DOI"),
        ("resolve", "Проверка точного DOI, PMID, PMCID или ERIC ID"),
        ("sources", "Источники, методы и условия доступа"),
        ("catalog", "Запросить конкретную операцию научного каталога"),
        ("mcp", "Запустить локальный сервер для агента"),
    ]:
        command = subcommands.add_parser(name, help=summary)
        if name == "check-quantity":
            command.add_argument("reported", help="Число и исходная единица из источника")
            command.add_argument("draft", help="Число и единица из черновика ответа")
            command.add_argument("--format", choices=("json",), default="json")
            continue
        command.add_argument("--profile", choices=("offline", "free-only"),
                             help="Границы доступа к источникам")
        if name == "mcp":
            command.add_argument("--stdio", action="store_true", help="Протокол по stdin/stdout")
            continue
        command.add_argument("--format", choices=("markdown", "json"), default="markdown")
        if name == "sources":
            select = command.add_mutually_exclusive_group()
            select.add_argument("--source", help="Показать, когда и как обращаться к одному источнику")
            select.add_argument("--intent", choices=tuple(TASKS), help="Выбрать источники по цели поиска")
            command.add_argument("--details", action="store_true", help="Полный реестр операций и условий")
        if name == "catalog":
            command.add_argument("source", help="Имя источника из sources")
            command.add_argument("method", help="Операция, доступная для источника")
            command.add_argument("value", nargs="?", default="", help="Публичные термины, ID или период")
            command.add_argument("--limit", type=int, default=3)
            command.add_argument("--dry-run", action="store_true")
            continue
        if name != "sources":
            command.add_argument("--library", type=Path, help="Личная библиотека метаданных SQLite")
            command.add_argument("--out", type=Path, help="Новая папка для файлов отчёта")
        if name in ("search", "research"):
            command.add_argument("question", help="Исследовательский вопрос")
            command.add_argument("--query-en", help="Английские поисковые термины для этого вопроса")
            command.add_argument("--id", dest="identifier", help="Ограничить поиск точным идентификатором")
            command.add_argument("--limit", type=int, default=5, help="Число результатов от 1 до 10")
            command.add_argument("--dry-run", action="store_true", help="Показать план до поиска")
        if name == "research":
            command.add_argument("--budget-seconds", type=int,
                                 help="Время для запросов ко всем источникам, включая повторы (1–65 секунд)")
        if name in ("verify-claim", "read-table"):
            command.add_argument("doi", help="DOI публикации")
        if name == "verify-claim":
            command.add_argument("claim", help="Одно проверяемое утверждение на языке источника")
            command.add_argument("--locator", help="Точное место в тексте или таблице")
        if name == "read-table":
            command.add_argument("--table", help="Подпись, например Table 1")
            command.add_argument("--row", help="Точный заголовок строки")
            command.add_argument("--column", help="Точный заголовок столбца")
        if name == "resolve":
            command.add_argument("identifier", help="DOI, PMID, PMCID или ERIC ID")
    return parser


def run_command(engine, options):
    if options.command in ("research", "search"):
        method = engine.research if options.command == "research" else engine.search
        research_options = {"budget_seconds": options.budget_seconds} if options.command == "research" else {}
        return method(options.question, query_en=options.query_en, identifier=options.identifier,
                      limit=options.limit, dry_run=options.dry_run, **research_options)
    elif options.command == "verify-claim":
        return engine.verify_claim(options.claim, options.doi, locator=options.locator)
    elif options.command == "read-table":
        return engine.read_table(options.doi, table=options.table, row=options.row, column=options.column)
    elif options.command == "resolve":
        return engine.resolve(options.identifier)
    elif options.command == "catalog":
        return engine.catalog(options.source, options.method, options.value, limit=options.limit,
                                dry_run=options.dry_run)
    else:
        return engine.sources_status(source=options.source, details=options.details, intent=options.intent)


def main(argv=None):
    parser = argument_parser()
    try:
        options = parser.parse_args(argv)
        if options.command == "check-quantity":
            from .quantities import check_quantity

            result = check_quantity(options.reported, options.draft)
            print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
            return 64 if result["status"] == "invalid_input" else 0
        ceiling = os.environ.get("SPRUT_SEARCH_PROFILE", "free-only")
        if ceiling not in ("offline", "free-only"):
            raise UsageError("SPRUT_SEARCH_PROFILE должен быть offline или free-only")
        profile = options.profile or ceiling
        if ceiling == "offline" and profile != ceiling:
            raise UsageError("SPRUT_SEARCH_PROFILE ограничивает этот процесс режимом offline")
        if options.command == "mcp":
            try:
                from .mcp import serve
            except ModuleNotFoundError as exc:
                if exc.name != "mcp":
                    raise
                print("Для MCP установите пакет из папки проекта: python -m pip install '.[mcp]'",
                      file=sys.stderr)
                return 3
            serve(Engine(profile=profile))
            return 0

        from .report import export_run, markdown

        engine = Engine(profile=profile, library=getattr(options, "library", None))
        interactive = (sys.stdin.isatty() and sys.stdout.isatty() and not getattr(options, "out", None)
                       and not getattr(options, "library", None))
        token = local_display.set(bool(interactive))
        try:
            report = run_command(engine, options)
        finally:
            local_display.reset(token)
        if getattr(options, "out", None) and report.get("delivery") == "local_display_only":
            raise UsageError("Эта операция доступна только для просмотра в локальном терминале.")

        if options.format == "json":
            print(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False))
        else:
            print(markdown(report))
        if getattr(options, "out", None):
            export_run(report, options.out)
        return {"source_error": 2, "not_called": 3, "invalid_input": 64}.get(report["status"], 0)
    except UsageError as exc:
        print(f"sprut-search: {exc}", file=sys.stderr)
        return 64
    except (OSError, ValueError) as exc:
        print(f"sprut-search: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
