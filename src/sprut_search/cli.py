"""Command-line interface shared by people and research agents."""

import argparse
import json
import os
import sys
from pathlib import Path

from .engine import Engine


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
        ("resolve", "Проверка точного DOI, PMID, PMCID или ERIC ID"),
        ("sources", "Источники, методы и условия доступа"),
        ("mcp", "Запустить локальный сервер для агента"),
    ]:
        command = subcommands.add_parser(name, help=summary)
        command.add_argument("--profile", choices=("offline", "free-only"),
                             help="Границы доступа к источникам")
        if name == "mcp":
            command.add_argument("--stdio", action="store_true", help="Протокол по stdin/stdout")
            continue
        command.add_argument("--format", choices=("markdown", "json"), default="markdown")
        if name != "sources":
            command.add_argument("--library", type=Path, help="Личная библиотека метаданных SQLite")
            command.add_argument("--out", type=Path, help="Новая папка для файлов отчёта")
        if name in ("search", "research"):
            command.add_argument("question", help="Исследовательский вопрос")
            command.add_argument("--query-en", help="Английские поисковые термины для этого вопроса")
            command.add_argument("--id", dest="identifier", help="Ограничить поиск точным идентификатором")
            command.add_argument("--limit", type=int, default=5, help="Число результатов от 1 до 10")
            command.add_argument("--dry-run", action="store_true", help="Показать план до поиска")
        if name == "resolve":
            command.add_argument("identifier", help="DOI, PMID, PMCID или ERIC ID")
    return parser


def main(argv=None):
    parser = argument_parser()
    try:
        options = parser.parse_args(argv)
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
        if options.command in ("research", "search"):
            method = engine.research if options.command == "research" else engine.search
            report = method(options.question, query_en=options.query_en, identifier=options.identifier,
                            limit=options.limit, dry_run=options.dry_run)
        elif options.command == "resolve":
            report = engine.resolve(options.identifier)
        else:
            report = engine.sources_status()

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
