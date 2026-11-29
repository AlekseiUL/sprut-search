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
              "offline": "выбран офлайн-режим", "dry_run": "показан план", "budget_exhausted": "достигнут общий лимит запросов или времени поиска",
              "time_budget_exhausted": "не хватило отведённого на поиск времени",
              "provider_slot_unavailable": "до окончания запроса не освободилось соединение с источником",
              "quota_store_unavailable": "локальное хранилище для соблюдения лимитов источника недоступно",
              "study_time_budget_exhausted": "остаток времени оставлен на вторую работу",
              "study_request_budget_exhausted": "оставшиеся сетевые запросы сохранены для второй работы",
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


def _passage_scope(passage):
    if passage.get("kind") == "table_cell":
        return "table_cell"
    return passage.get("read_scope", "fulltext_passage")


def _next_check(run, result, en):
    """Give a next step that is possible under this run's access and evidence limits."""
    def tr(ru, eng):
        return eng if en else ru

    if result == "needs_clarification":
        return run.get("clarification")
    if result in {"invalid_input", "search_plan", "bibliography_requested", "catalog_record"}:
        return None
    if run["operation"] == "verify_claim" and result == "unresolved":
        if run.get("profile") == "offline":
            return tr("Завершите ответ по доступной локальной копии. Если в ней нет нужного места, укажите пробел.",
                      "Finish from an accessible local copy. If the relevant passage is unavailable, state the gap.")
        if run.get("reason") in {"archive_copy_unavailable", "licensed_text_unavailable"}:
            return tr("Текст для этой проверки недоступен. Завершите ответ по независимо проверенным первоисточникам "
                      "и укажите пробел. Новую первичную работу можно проверить по её DOI.",
                      "The text for this check is unavailable. Finish from independently checked primary sources "
                      "and state the gap. A new primary study can be checked under its own DOI.")
        if run.get("reason") in {"check_record_and_editorial_notices", "editorial_status", "editorial_notice"}:
            action = tr("Учтите исправления издателя при оценке этой версии.",
                        "Consider the publisher’s editorial notices when assessing this version.")
        elif run.get("review_passages") or run.get("nearby_locations") or run.get("evidence"):
            action = tr("Сверьте указанные места вручную. Сохраните группу, сравнение, показатель и единицы.",
                        "Compare the indicated passages yourself. Keep the group, comparison, outcome and units.")
        else:
            action = tr("Используйте уже проверенные первоисточники.", "Use primary sources you have already checked.")
        return action + tr(" Завершите ответ и укажите, что осталось неясным. Повтор оправдан только с более точным "
                           "локатором SPRUT для этой статьи. Новую первичную работу проверяйте по её DOI.",
                           " Finish the answer and state what remains unresolved. Recheck only with a more precise "
                           "SPRUT locator for this paper. Check a new primary study under its own DOI.")
    if run.get("profile") == "offline":
        return tr("Сверьте вопрос с разрешённой локальной копией статьи.",
                  "Check the question against an accessible local copy of the paper.")
    if run.get("review_passages") or run.get("nearby_locations"):
        return tr("Сверьте формулировку с указанным местом вручную. Проверьте группу, сравнение, показатель и единицы.",
                  "Compare the wording with the indicated location. Check the group, comparison, outcome and units.")
    reason = run.get("reason")
    if reason in {"check_record_and_editorial_notices", "editorial_status"} or (
            run.get("verdict") in {"supports", "contradicts"} and run["status"] == "partial"
            and any(c["provider"] == "crossref" and c["status"] in {"not_called", "source_error"}
                    for c in run.get("coverage", []))):
        return tr("Откройте страницу издателя и сверьте фрагмент с последними исправлениями этой работы.",
                  "Check the cited version against the publisher’s corrections and editorial notices.")
    if result in {"table_index", "unresolved"} and run.get("available_tables"):
        return tr("Выберите таблицу и передайте в read_table её название, точные подписи строки и столбца.",
                  "Call read_table with the table label and the exact row and column labels shown.")
    if result in {"unresolved", "bibliography_only"}:
        if run.get("study_pair"):
            return tr("Найдите раздел результатов обеих работ и сравните исходы для одинаковых групп и показателей.",
                      "Locate the results of both studies and compare the same groups and outcomes.")
        if run["status"] == "source_error":
            return tr("Повторите поиск, когда источник снова станет доступен.",
                      "Repeat the search when the source is available again.")
        if not run.get("records"):
            return tr("Уточните DOI, название работы или поисковые термины для объекта и показателя.",
                      "Supply a DOI or title, or refine the search terms for the population and outcome.")
        return tr("Откройте доступную версию указанной работы и найдите в результатах абзац или строку таблицы "
                  "с показателем и условиями из вопроса.",
                  "Open an accessible version of a listed paper. Find a results paragraph or table row that "
                  "reports the requested outcome under the conditions in the question.")
    return None


_READING_GAPS = {
    "archive_copy_unavailable": ("Архивная копия не найдена", "No matching archived copy was identified"),
    "licensed_text_unavailable": ("Не получен текст с подходящей лицензией", "No eligible licensed text was retrieved"),
    "no_eligible_copy_identified": ("Не найдены ни архивная копия, ни подходящая лицензированная аннотация",
                                    "Neither an archived copy nor an eligible licensed abstract was identified"),
    "no_eligible_passages": ("Доступная запись не вернула подходящий фрагмент",
                             "The available record returned no eligible passages"),
    "no_matching_passage": ("Среди прочитанных мест не найдено подтверждение",
                            "No passage read established the requested finding"),
    "reading_not_attempted": ("Эта запись не дошла до чтения в данном запуске", "This record was not read in this run"),
    "check_record_and_editorial_notices": ("Проверьте версию и исправления", "Check the version and editorial notices"),
}


def _primary_handoffs(run, located):
    """Keep a manual reading link and the obstacle attached to the same work."""
    handoffs = []
    for record in run.get("records", []):
        doi = parse_id(record.get("doi"))
        pmc = parse_id(record.get("pmcid"))
        if (record.get("record_id") in located or record.get("identity_conflict")
                or not (doi and doi[0] == "doi" or pmc and pmc[0] == "pmcid")):
            continue
        source = {"record_id": record["record_id"]}
        if doi and doi[0] == "doi":
            source["publisher_url"] = "https://doi.org/" + quote(doi[1], safe="/")
        if pmc and pmc[0] == "pmcid":
            source["archive_url"] = f"https://pmc.ncbi.nlm.nih.gov/articles/{pmc[1]}/"
        reads = [entry for entry in run.get("coverage", []) if entry.get("record_id") == record["record_id"]
                 and entry.get("operation") == "read_passages"]
        if reads:
            source["reader_results"] = [
                {"provider": entry["provider"], "status": entry["status"], "reason": entry.get("reason")}
                for entry in reads]
        reason = run.get("reason")
        if record.get("integrity") not in (None, "unknown"):
            reason = "check_record_and_editorial_notices"
        elif not reason:
            if any(row["status"] == "ok" for row in reads):
                reason = "no_matching_passage"
            elif reads:
                reason = reads[-1].get("reason") or "no_eligible_passages"
            elif not pmc and not record.get("licensed_abstract_available"):
                reason = "no_eligible_copy_identified"
            else:
                reason = "reading_not_attempted"
        source["reason"] = reason
        handoffs.append(source)
    return handoffs


def _compared_sources(run, dois, handoffs, findings):
    rows = []
    for doi in dois:
        record = next((r for r in run["records"] if r.get("doi") == doi), None)
        rid = record["record_id"] if record else "doi:" + doi
        evidence_ids = list(dict.fromkeys(
            eid for finding in findings if finding["record_id"] == rid for eid in finding["evidence_ids"]))
        leads = [p["locator"] for p in run.get("review_passages", []) if p["record_id"] == rid]
        row = dict(doi=doi, publisher_url="https://doi.org/" + quote(doi, safe="/"), record_id=rid,
                   evidence_ids=evidence_ids, review_locators=leads)
        if run["plan"]["dry_run"]:
            row["status"] = "planned"
        elif not record:
            row["status"] = "unresolved_identifier"
            row["lookup"] = [{k: item[k] for k in ("provider", "status", "reason")}
                             for item in run["coverage"] if item["record_id"] == rid]
        elif record.get("identity_conflict"):
            row["status"] = "identity_conflict"
        elif evidence_ids:
            row["status"] = "cited_finding"
        elif leads:
            row["status"] = "passages_for_review"
        else:
            row["status"] = "metadata_only"
            fallback = "offline_metadata_only" if run.get("profile") == "offline" else "no_matching_passage"
            row["reason"] = next((s["reason"] for s in handoffs if s["record_id"] == rid), fallback)
        rows.append(row)
    return rows


def answer_context(run):
    """Index admissible evidence for an answer. Keep passages and table values in the original ledger."""
    evidence = {e["evidence_id"]: e for e in run.get("evidence", [])}
    findings = []
    operation = run["operation"]
    for claim in run.get("claims", []):
        ids = [key for key in claim["evidence_ids"] if key in evidence and
               evidence[key]["record_id"] == claim["record_id"]]
        if ids:
            findings.append(dict(claim_id=claim["claim_id"], record_id=claim["record_id"], evidence_ids=ids))
    if operation in {"verify_claim", "read_table"} and (
            run.get("verdict") in {"supports", "contradicts"} or run.get("cell")):
        findings.extend(dict(record_id=e["record_id"], evidence_ids=[key]) for key, e in evidence.items())
    if run["status"] in {"needs_clarification", "invalid_input"}:
        result = run["status"]
    elif run.get("plan", {}).get("dry_run"):
        result = "search_plan"
    elif run.get("answer_scope") in {"catalog_record", "bibliography_requested"}:
        result = run["answer_scope"]
    elif findings:
        result = run.get("verdict") or ("reported_cell" if operation == "read_table" else "cited_findings")
    elif operation == "read_table" and run.get("available_tables") and not run.get("reason"):
        result = "table_index"
    elif operation == "research" and run.get("review_passages"):
        result = "passages_for_review"
    elif operation == "research" and run.get("records"):
        result = "bibliography_only"
    else:
        result = "unresolved"
    scopes = {key: _passage_scope(evidence[key]) for finding in findings for key in finding["evidence_ids"]}
    context = dict(result=result, findings=findings, evidence_scopes=scopes)
    if (operation in {"research", "verify_claim", "read_table"} and run.get("profile") != "offline"
            and result in {"unresolved", "bibliography_only", "passages_for_review", "cited_findings"}
            and not (operation == "read_table" and run.get("available_tables"))):
        located = {p.get("record_id") for p in [*run.get("review_passages", []), *run.get("evidence", [])]}
        handoffs = _primary_handoffs(run, located)
        if handoffs:
            context["primary_sources"] = handoffs
    next_check = _next_check(run, result, run.get("plan", {}).get("language") == "en")
    if run.get("missing_evidence_years"):
        context.update(result="incomplete_comparison", missing_evidence_years=run["missing_evidence_years"])
    compared = run.get("plan", {}).get("comparison_dois")
    if compared:
        rows = _compared_sources(run, compared, context.get("primary_sources", []), findings)
        context["compared_sources"] = rows
        if not run["plan"]["dry_run"]:
            has_both = all(row["status"] == "cited_finding" for row in rows)
            context["result"] = "individual_findings" if has_both else "incomplete_comparison"
    is_comparison = compared or run.get("study_pair") or run.get("plan", {}).get("compared_publication_years")
    english = run.get("plan", {}).get("language") == "en"
    if run.get("profile") != "offline" and context["result"] == "incomplete_comparison":
        if findings:
            next_check = ("Give the verified result with its primary link and locator now. Identify the missing "
                          "result and why it could not be checked. A cross-study difference remains open."
                          if english else "Дайте подтверждённый результат со ссылкой и точным местом. Назовите "
                          "недостающую величину и причину пробела. Различие между работами пока не установлено.")
        else:
            next_check = ("Name the requested papers and the evidence still missing for each. Cite any passages "
                          "you independently checked. The cross-study difference remains open."
                          if english else "Назовите запрошенные работы и недостающие свидетельства по каждой. "
                          "Если вы сами сверили фрагменты, укажите их. Различие между работами пока не установлено.")
    elif is_comparison and findings and context["result"] in {"individual_findings", "cited_findings"}:
        next_check = ("Compare groups, outcomes and units. If comparable, lead with the direction and magnitude "
                      "in words and cite each study's values. For your own calculation show the operands, operation "
                      "and denominator, with units. If the studies measure different things, explain the difference."
                      if english else "Сопоставьте группы, показатели и единицы. Если они сопоставимы, сначала объясните "
                      "словами направление и величину различия. Приведите значения из обеих работ со ссылками. Для "
                      "своего пересчёта покажите исходные числа, действие и знаменатель при делении вместе с единицами. "
                      "Если работы измеряют разное, объясните конкретное различие.")
    if result == "passages_for_review" and run.get("plan", {}).get("framework_phrase"):
        records = {r["record_id"]: r for r in run["records"] if r.get("version")}
        passage = next((p for p in run["review_passages"]
                        if p.get("reading_hint") == "check_reported_use" and p["record_id"] in records
                        and all(p.get(k) for k in ("locator", "url", "text", "attribution", "license_url"))), None)
        if passage:
            keys = ("record_id", "url", "locator", "section", "read_scope")
            context["first_check"] = {k: passage[k] for k in keys}
            context["first_check"]["title"] = records[passage["record_id"]]["title"]
            next_check = (
                "Read the matched author sentence in manual_review. Check the exact software, what the authors "
                "did and any conditions in the question. Once checked, give the example with its primary link "
                "and location, and state what remains open."
                if english else
                "Прочитайте указанное авторское предложение в manual_review. Сверьте точное название программы, "
                "действия авторов и условия вопроса. После проверки дайте пример со ссылкой и точным местом. "
                "Укажите, что осталось открытым."
            )
    if next_check:
        context["next_check"] = next_check
    return context


def _citation(passage):
    label = " · ".join(filter(None, [passage.get("section"), passage["locator"]]))
    doi = parse_id(passage.get("doi") or passage.get("record_id"))
    doi_url = "https://doi.org/" + doi[1] if doi and doi[0] == "doi" else None
    if doi_url and parse_id(passage["url"]) == doi:
        label += " · DOI " + doi[1]
    parts = [_link(label, passage["url"])]
    if doi_url and parse_id(passage["url"]) != doi:
        parts.append(_link("DOI " + doi[1], doi_url))
    return " · ".join([*parts, _inline(passage["attribution"]), _link(passage["license"], passage["license_url"])])


def _source_lines(passage, tr, shown_context, *, show_text=True):
    cell = passage.get("table")
    if cell:
        row = cell["row"]
        if cell.get("row_headers"):
            row = " / ".join(cell["row_headers"]) + " — " + row
        lines = [f"**{_inline(cell['value'])}** · {_inline(cell['column'])}",
                 _inline(row) + " · " + _inline(cell["label"]) + " · " + _inline(cell["caption"])]
        if cell.get("note"):
            lines.append(tr("Примечание авторов", "Authors’ note") + " — " + _inline(cell["note"]))
    else:
        lines = ["> " + _inline(passage["text"])] if show_text else []
        if _passage_scope(passage) == "abstract_passage":
            lines.insert(0, tr("Из аннотации авторов", "From the authors’ abstract"))
    lines.append(_citation(passage))
    context = []
    for item in passage.get("context", []):
        key = (passage["url"], item["locator"], item["text"])
        if key in shown_context or item["text"] == passage["text"]:
            continue
        shown_context.add(key)
        context.append("> " + _inline(item["text"]) + "\n\n" + _link(item["locator"], passage["url"]))
    if context:
        summary = tr("Прочитать в контексте", "Read in context")
        lines.extend([f"<details><summary>{summary}</summary>", *context, "</details>"])
    return [line for item in lines for line in (item, "")]


def markdown(run):
    if run["operation"] == "catalog" or run.get("answer_scope") == "catalog_record":
        lines = [f"# {_inline(run['source'])} · {_inline(run['method'])}", ""]
        for rec in run["records"]:
            parts = [rec["id"], rec["kind"], rec.get("version"), rec.get("value"), rec.get("unit"),
                     rec.get("period"), rec.get("locator"), rec.get("attribution")]
            fields = " · ".join(_inline(str(x)) for x in parts if x is not None and x != "")
            lines.append(f"- {_link(rec['title'], rec['url'])} — {fields}")
            if run["source"] == "openml" and rec.get("field_urls"):
                for key in ("number_of_instances", "default_target_attribute"):
                    label = _link(key, rec["field_urls"][key])
                    value = rec.get(key)
                    lines.append(f"  - {label} — {_inline(str(value))}" if value is not None else f"  - {label}")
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
    scientific = run["operation"] in {"research", "verify_claim", "read_table"}
    context = answer_context(run) if scientific else {}
    result = context.get("result")
    shown_context = set()
    if context.get("compared_sources") and not plan.get("dry_run"):
        labels = {"cited_finding": tr("есть подтверждённый результат", "cited finding"),
                  "passages_for_review": tr("есть фрагмент для сверки", "passage for review"),
                  "metadata_only": tr("только библиография", "metadata only"),
                  "identity_conflict": tr("расхождение идентификаторов", "conflicting identifiers"),
                  "unresolved_identifier": tr("запись не получена", "record not retrieved")}
        for source in context["compared_sources"]:
            lines.extend([_link(source["doi"], source["publisher_url"]) + " — " + labels[source["status"]], ""])
    if result == "bibliography_only":
        lines += [tr("Найдены работы по теме. Проверить ответ на вопрос по фрагменту первоисточника пока не удалось.",
                     "The search found related papers. A primary-source passage establishing the answer is still missing."), ""]
    if result == "passages_for_review":
        lines += [tr("Найдены фрагменты первоисточников для проверки. По ним пока не удалось подтвердить вывод "
                     "со всеми условиями вопроса.",
                     "Relevant primary-source passages are available for review. The complete answer under the "
                     "requested conditions remains unresolved."), ""]
    if run.get("verdict"):
        names = {"supports": "подтверждает", "contradicts": "противоречит", "insufficient": "недостаточно сведений"}
        lines += [tr("Проверка тезиса", "Claim check") + " — " + tr(names[run["verdict"]], run["verdict"]), ""]
        if run.get("explanation"):
            lines.extend([_inline(run["explanation"]), ""])
        if run.get("retry", {}).get("suppressed"):
            lines.extend([tr("Использованы сведения из предыдущей проверки в этой сессии. Новых сетевых запросов — 0.",
                             "This call used an earlier check from this session and made 0 new network requests."), ""])
    if context.get("findings") and run["operation"] == "research":
        evidence = {e["evidence_id"]: e for e in run["evidence"]}
        claims = {c["claim_id"]: c for c in run["claims"]}
        for finding in context["findings"]:
            claim = claims[finding["claim_id"]]
            if claim["kind"] != "table_cell":
                lines.extend([_inline(claim["text"]), ""])
            for eid in finding["evidence_ids"]:
                ev = evidence[eid]
                lines.extend(_source_lines(ev, tr, shown_context, show_text=ev["text"] != claim["text"]))
    if run["operation"] in ("verify_claim", "read_table"):
        if run.get("evidence") and run.get("verdict") == "insufficient":
            lines += [tr("Фрагменты для сопоставления", "Passages to compare"), ""]
        for ev in run.get("evidence", []):
            lines.extend(_source_lines(ev, tr, shown_context))
    foreground_gap = None
    if result in {"bibliography_only", "unresolved", "passages_for_review"} and not run.get("explanation"):
        if run.get("gaps"):
            foreground_gap = run.get("passage_gap") or run["gaps"][-1]
            lines.extend([_inline(foreground_gap), ""])
        elif run.get("reason"):
            reason = run["reason"]
            lines.extend([tr("Причина", "Reason") + " — " + _inline(REASONS_RU.get(reason, reason) if not en else reason), ""])
    if run.get("review_passages"):
        lines += ["## " + tr("Для самостоятельной проверки", "For manual comparison"), ""]
        for passage in run["review_passages"]:
            lines.extend(_source_lines(passage, tr, shown_context))
    elif run.get("nearby_locations"):
        for place in run["nearby_locations"]:
            lines.extend([_link(place["locator"], place["url"]), ""])
    if context.get("next_check") and result != "needs_clarification":
        lines.extend([tr("Следующий шаг", "Next check") + " — " + _inline(context["next_check"]), ""])
    if run.get("available_tables") and not run.get("cell"):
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
        handoffs = {item["record_id"]: item for item in context.get("primary_sources", [])}
        for rec in run["records"]:
            origins = ", ".join(PROVIDERS.get(o["provider"], o["provider"]) for o in rec["origins"])
            kind = rec["kind"] if en else TYPES_RU.get(rec["kind"], rec["kind"])
            meta = [str(s) for s in (rec.get("year"), kind, origins) if s]
            scope = {"fulltext_passage": tr("прочитан фрагмент статьи", "article passage read"),
                     "abstract_passage": tr("прочитана аннотация", "abstract read")}.get(
                         rec["read_scope"], tr("библиографическая запись", "bibliographic record"))
            if rec.get("version"):
                meta.append("v" + _inline(rec["version"]))
            meta.extend([_inline(rec["record_id"]), scope])
            if rec.get("identity_conflict"):
                meta.append(tr("расхождение идентификаторов", "identifier conflict"))
            if rec.get("integrity") not in (None, "unknown"):
                meta.append(rec["integrity"])
            lines.append(f"- {_link(rec['title'], rec.get('url'))} — {' · '.join(meta)}.")
            handoff = handoffs.get(rec["record_id"])
            if handoff:
                reason = handoff["reason"]
                details = [tr(*_READING_GAPS.get(reason, (REASONS_RU.get(reason, reason), reason.replace("_", " "))))]
                if handoff.get("publisher_url") and handoff["publisher_url"] != rec.get("url"):
                    details.append(_link(tr("Статья по DOI", "Publisher via DOI"), handoff["publisher_url"]))
                if handoff.get("archive_url") and handoff["archive_url"] != rec.get("url"):
                    details.append(_link(tr("Копия в PMC", "PMC copy"), handoff["archive_url"]))
                lines.append("  - " + " · ".join(details))
            for link in rec.get("relations", []):
                doi = parse_id(link.get("id"))
                if link.get("direction") == "updated-by" and doi and doi[0] == "doi":
                    lines.append("  - " + tr("Сообщение издателя", "Publisher notice") + " — " +
                                 _link(doi[1], "https://doi.org/" + doi[1]) + ".")
        lines.append("")
    remaining_gaps = [gap for gap in run.get("gaps", []) if gap not in (foreground_gap, run.get("explanation"))]
    if run.get("coverage") or remaining_gaps:
        lines += ["## " + tr("Границы поиска", "Search coverage"), ""]
        lines.extend(_coverage_line(row, en) for row in run["coverage"])
        lines += ["- " + _inline(gap) for gap in remaining_gaps]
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
