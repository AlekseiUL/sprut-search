"""Render the evidence ledger for people and export an explicitly requested run."""
import csv
import json
import os
import re
from pathlib import Path
from urllib.parse import quote, urlsplit

from .records import parse_id


PROVIDERS = {"crossref": "Crossref", "datacite": "DataCite", "europe_pmc": "Europe PMC",
             "eric": "ERIC", "local_library": "SQLite"}
TYPES_RU = {"publication": "публикация", "dataset": "набор данных", "software": "научное ПО",
            "review": "обзор", "preprint": "препринт", "correction": "исправление", "retraction": "отзыв"}
STATUS_RU = {"ok": "выполнено", "partial": "частичный результат", "empty": "подходящих записей нет",
             "needs_clarification": "нужно уточнение", "not_called": "поиск пропущен",
             "source_error": "сбой источников", "invalid_input": "проверьте запрос"}
REASONS_RU = {"timeout": "истёк срок ожидания", "rights_unknown": "условия использования текста не подтверждены",
              "rate_limited": "достигнут лимит источника", "cooldown": "источник попросил сделать паузу",
              "offline": "выбран офлайн-режим", "dry_run": "показан план", "budget_exhausted": "исчерпан бюджет времени",
              "full_text_unavailable": "полный текст недоступен", "identity_mismatch": "идентификаторы не совпали"}


def _coverage_line(row, en):
    provider = PROVIDERS.get(row["provider"], row["provider"])
    action = row["operation"]
    if not en:
        action = {"search": "поиск", "resolve": "сверка ID", "read_passages": "чтение текста"}.get(action, action)
    state = row["status"]
    if state == "ok":
        units = ("passages" if en else "доступных фрагментов") if row["operation"] == "read_passages" else (
            "records" if en else "записей")
        outcome = f"{units} — {row['n_received']}"
    elif state == "empty":
        outcome = "no records" if en else "совпадений нет"
    else:
        outcome = state if en else STATUS_RU.get(state, state)
    if row.get("reason"):
        reason = row["reason"] if en else REASONS_RU.get(row["reason"], row["reason"])
        outcome += f" ({reason})"
    return f"- {provider}, {action} — {outcome}."


def _inline(value):
    text = " ".join(str(value or "").split())
    return re.sub(r"([\\\[\]*_\x60<>])", r"\\\1", text)


def _link(label, url):
    parsed = urlsplit(url or "")
    if parsed.scheme not in ("https", "http") or not parsed.netloc:
        return _inline(label)
    return "[" + _inline(label) + "](" + quote(url, safe=":/%#?&=+@,;~-._") + ")"


def markdown(run):
    if run["operation"] == "catalog" or run.get("answer_scope") == "catalog_record":
        lines = [f"# {_inline(run['source'])} · {_inline(run['method'])}", ""]
        for rec in run["records"]:
            parts = [rec["id"], rec["kind"], rec.get("version"), rec.get("value"), rec.get("unit"),
                     rec.get("period"), rec.get("locator"), rec.get("attribution")]
            fields = " · ".join(_inline(str(x)) for x in parts if x is not None and x != "")
            lines.append(f"- {_link(rec['title'], rec['url'])} — {fields}")
            if rec.get("read_scope") == "licensed_passage":
                lines.extend([_inline(rec["text"]), _link("License", rec["license_url"])])
                if rec.get("table", {}).get("note"):
                    lines.append(_inline(rec["table"]["note"]))
        lines.extend("- " + _inline(gap) for gap in run["gaps"])
        if run.get("source_url") and not run["records"]:
            lines.append(_link(run["source"], run["source_url"]))
        if run.get("clarification"):
            lines.append(run["clarification"])
        return "\n".join([*lines, "", f"{run['status']} · {run['checked_at']}"])
    if run["operation"] == "sources":
        lines = ["# Источники SPRUT Search", ""]
        if run.get("workflow"):
            lines.extend([run["workflow"], ""])
        if run.get("intents"):
            lines.extend(["--intent · " + ", ".join(run["intents"]), ""])
        lines.extend(run.get("gaps", []))
        for key, source in run["sources"].items():
            lines.append(f"- {_link(key, source['docs_url'])} — {', '.join(source['capabilities'])} "
                         f"({_inline(source.get('status', 'verified_default'))}).")
            if run.get("intent") or len(run["sources"]) == 1:
                for method, op in source.get("operations", {}).items():
                    guide = op["query_guidance"]
                    lines.append(f"  - `{method}` ({op['status']}) · {guide['when']} {guide['how']} "
                                 f"Пример — `{op['example']}`.")
                    if not op["status"].startswith("verified"):
                        lines.append(f"    {_inline(op['note'])}")
        for extra in run.get("additional_sources", []):
            lines.append(f"- {_link(extra['name'], extra['url'])} — {extra['purpose']} (ручной поиск).")
        return "\n".join(lines)
    plan = run.get("plan", {})
    en = plan.get("language") == "en"
    def tr(ru, eng):
        return eng if en else ru
    lines = ["# " + _inline(run.get("question") or tr("Исследование", "Research")), ""]
    if run.get("clarification"):
        lines.extend([run["clarification"], ""])
    if plan.get("dry_run"):
        lines.append(tr("Поисковая фраза", "Search terms") + " — " + _inline(plan["search_query"]))
        if plan.get("identifier"):
            lines.append("ID — " + _inline(plan["identifier"]))
        lines.append(tr("Источники", "Sources") + " — " + ", ".join(plan.get("providers", [])))
    if run.get("verdict"):
        names = {"supports": "подтверждает", "contradicts": "противоречит", "insufficient": "недостаточно сведений"}
        lines += [tr("Проверка тезиса", "Claim check") + " — " + tr(names[run["verdict"]], run["verdict"]), ""]
        if run.get("explanation"):
            lines.extend([_inline(run["explanation"]), ""])
    if run["operation"] in ("verify_claim", "read_table"):
        for ev in run.get("evidence", []):
            lines.extend([_inline(ev["text"]), _link(ev["locator"], ev["url"]) + " · " +
                          _inline(ev["attribution"]) + " · " + _link(ev["license"], ev["license_url"]), ""])
            if ev.get("table", {}).get("note"):
                lines.extend([_inline(ev["table"]["note"]), ""])
    if run.get("available_tables"):
        lines += ["## " + tr("Таблицы", "Tables"), ""]
        for table in run["available_tables"]:
            lines.extend([_link(table["label"], table["url"]) + " — " + _inline(table["caption"]),
                          tr("Строки", "Rows") + " — " + _inline(" · ".join(table["rows"])),
                          tr("Столбцы", "Columns") + " — " + _inline(" · ".join(table["columns"])),
                          _inline(table["attribution"]) + " · " + _link("License", table["license_url"]), ""])
    if run.get("study_pair"):
        pair = run["study_pair"]
        lines.extend(["## " + tr("Оригинал и репликация", "Original and replication"), ""])
        for role, label in (("original", tr("Оригинал", "Original")), ("replication", tr("Репликация", "Replication"))):
            rec = next((r for r in run["records"] if r["record_id"] == pair.get(role)), None)
            if rec:
                lines.append(label + " — " + _link(rec["title"], rec["url"]))
        if pair.get("relationship"):
            relation = (tr("связь версий указана издателем", "publisher-declared replication relationship")
                        if pair["relationship"] == "publisher_relation" else
                        tr("авторы и год оригинала в названии репликации и точный DOI в списке литературы",
                           "original authors and year in the replication title and original DOI in its references"))
            lines.append(tr("Основание", "Basis") + " — " + relation + ".")
        lines.append("")
    if run.get("claims"):
        lines += ["## " + tr("Что известно", "Findings"), ""]
        evidence = {e["evidence_id"]: e for e in run["evidence"]}
        for claim in run["claims"]:
            ev = evidence[claim["evidence_ids"][0]]
            label = tr("Фрагмент", "Excerpt") if claim["kind"] == "excerpt" else tr("По тексту статьи", "From the article")
            lines += [f"- **{label}.** {_inline(claim['text'])} "
                      f"{_link(ev['locator'], ev['url'])} · {_inline(ev['attribution'])} · "
                      f"{_link(ev['license'], ev['license_url'])}", ""]
    if run.get("answer_scope") == "bibliography_requested" and run.get("records"):
        count = len(run["records"])
        if run.get("unverified_file_access"):
            lines += [tr(f"Библиографических кандидатов — {count}.",
                         f"Bibliographic candidates — {count}."), ""]
        else:
            lines += [tr(f"Подходящих записей в отобранной выдаче — {count}.",
                     f"Matching records in the selected results — {count}."), ""]
    if run.get("records"):
        lines += ["## " + tr("Что открыть", "Sources to open"), ""]
        for rec in run["records"]:
            origins = ", ".join(PROVIDERS.get(o["provider"], o["provider"]) for o in rec["origins"])
            kind = rec["kind"] if en else TYPES_RU.get(rec["kind"], rec["kind"])
            meta = [str(s) for s in (rec.get("year"), kind, origins) if s]
            scope = (tr("проверен фрагмент", "passage verified") if rec["read_scope"] == "fulltext_passage"
                     else tr("библиографическая запись", "bibliographic record"))
            if rec.get("version"):
                meta.append("v" + _inline(rec["version"]))
            meta.extend([_inline(rec["record_id"]), scope])
            if rec.get("identity_conflict"):
                meta.append(tr("расхождение идентификаторов", "identifier conflict"))
            if rec.get("integrity") not in (None, "unknown"):
                meta.append(rec["integrity"])
            lines.append(f"- {_link(rec['title'], rec.get('url'))} — {' · '.join(meta)}.")
            for link in rec.get("relations", []):
                doi = parse_id(link.get("id"))
                if link.get("direction") == "updated-by" and doi and doi[0] == "doi":
                    lines.append("  - " + tr("Сообщение издателя", "Publisher notice") + " — " +
                                 _link(doi[1], "https://doi.org/" + doi[1]) + ".")
        lines.append("")
    if run.get("coverage") or run.get("gaps"):
        lines += ["## " + tr("Границы поиска", "Search coverage"), ""]
        lines.extend(_coverage_line(row, en) for row in run["coverage"])
        lines += ["- " + _inline(gap) for gap in run["gaps"]]
        if run.get("snapshot_at"):
            lines.append("- " + tr("Последнее сохранение", "Most recent library update") + " — " + run["snapshot_at"])
    for extra in run.get("additional_sources", []):
        lines += ["", tr("Дополнительный ручной поиск", "Additional manual search") + " — " +
                  _link(extra["name"], extra["url"]) + "."]
    status = run["status"] if en else STATUS_RU.get(run["status"], run["status"])
    lines += ["", f"{tr('Статус', 'Status')} — {status} · {run.get('checked_at', '')}"]
    return "\n".join(lines).strip()


def _json(value):
    return json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False)


def _csv_cell(text):
    # Spreadsheet programs may execute user-supplied titles starting with formula markers.
    s = "" if text is None else str(text)
    return "'" + s if s.lstrip().startswith(("=", "+", "-", "@", "\t", "\r")) else s


def export_run(run, directory):
    if run.get("delivery") == "local_display_only":
        raise ValueError("This restricted operation is for local display only.")
    directory = Path(directory)
    directory.mkdir(mode=0o700, parents=False, exist_ok=False)
    paths = []
    def output(name, content):
        path = directory / name
        paths.append(path)
        path.write_text(content, encoding="utf-8")
    try:
        output("report.md", markdown(run) + "\n")
        output("coverage.json", _json(run["coverage"]) + "\n")
        output("evidence.jsonl", "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in run["evidence"]))
        output("run.json", _json(run) + "\n")
        used = {c["record_id"] for c in run["claims"]}
        fields = "record_id kind title year version doi url origins access read_scope license_url attribution used_in_claims".split()
        csv_path = directory / "sources.csv"
        paths.append(csv_path)
        with csv_path.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=fields)
            writer.writeheader()
            for rec in run["records"]:
                row = {f: _csv_cell(rec.get(f)) for f in fields}
                row["origins"] = json.dumps(rec["origins"], ensure_ascii=False)
                row["used_in_claims"] = rec["record_id"] in used
                writer.writerow(row)
    except BaseException:
        for path in paths:
            path.unlink(missing_ok=True)
        os.rmdir(directory)
        raise
