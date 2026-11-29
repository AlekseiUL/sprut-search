"""Bounded research runs shared by the CLI and each individual MCP session."""
import hashlib
import re
import sqlite3
import time
import uuid
from collections import OrderedDict
from datetime import datetime, timezone
from threading import Lock

from .world_bank import Clarification
from . import __version__, catalog, catalog_routing, interpret, library as shelf, privacy, sources
from .source_http import (MAX_RUN_ATTEMPTS, MAX_RUN_SECONDS, attempts, bounded_run, deadline_reason, request_deadline,
                          reserve_for_second_study, run_deadline, valid_budget)
from .source_open_article import run_deposit, use_run_deposits
from .cancel import checkpoint
from .discovery import (EDUCATION, framework_passage_priority, framework_pattern, framework_query,
                        matches_framework_topic, suggestions)
from .records import compatible, parse_id, reconcile
from .registry import REGISTRY
from .search_tasks import TASKS
from .query_guidance import for_operation
from .question import compares_dois, references_in
from . import article_tables, claim_check, research_routes, research_terms
from .claim_retry import ClaimRetryHistory


def _with_answer_context(report):
    from .report import answer_context
    records = {r.get("record_id"): r for r in report.get("records", [])}
    for passage in report.get("review_passages", []):
        record = records.get(passage.get("record_id"))
        if record is not None and record.get("read_scope") == "metadata":
            _mark_read(record, passage)
    report["answer_context"] = answer_context(report)
    return report


def _mark_read(record, passage):
    scope = passage.get("read_scope", "fulltext_passage")
    record.update(read_scope=scope, reuse="licensed_passage", license_url=passage["license_url"],
                  attribution=passage["attribution"])
    if scope == "fulltext_passage":
        record["access"] = "open"


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def routes(kind, identifier, topic):
    if identifier and identifier[0] == "eric":
        return ["eric"]
    if identifier:
        return (["crossref", "europe_pmc", "datacite"] if identifier[0] == "doi"
                else ["europe_pmc"])
    if kind == "publication" and EDUCATION.search(topic):
        return ["eric", "crossref", "europe_pmc"]
    if kind in ("dataset", "software"):
        return ["datacite", "zenodo" if kind == "dataset" else "github"]
    if re.search(r"\b(?:preprints?|arxiv|astrophys\w*|astronom\w*|препринт\w*|астроном\w*|астрофиз\w*)\b", topic, re.I):
        return ["arxiv", "crossref", "europe_pmc"]
    if re.search(r"\b(?:pubmed|clinical|epidemiolog\w*|клиническ\w*|эпидемиолог\w*)\b", topic, re.I):
        return ["pubmed", "europe_pmc", "crossref"]
    return ["crossref", "europe_pmc"]


def coverage(report, provider, operation, status, *, count=0, reason=None, record_id=None):
    report["coverage"].append(dict(provider=provider, operation=operation, status=status,
                                   n_received=count, reason=reason, record_id=record_id,
                                   called=status != "not_called", checked_at=now()))


def invoke(report, provider, operation, request, deadline, record_id=None):
    checkpoint()
    deadline = request_deadline(deadline)
    if time.monotonic() >= deadline:
        coverage(report, provider, operation, "not_called", reason=deadline_reason(deadline),
                 record_id=record_id)
        return []
    before = attempts()
    try:
        results = request()
    except sources.SourceError as exc:
        skipped = exc.code == "cooldown" or (exc.code in (
            "time_budget_exhausted", "study_time_budget_exhausted", "study_request_budget_exhausted",
            "provider_slot_unavailable", "quota_store_unavailable", "budget_exhausted",
        ) and attempts() == before)
        state = "not_called" if skipped else "source_error"
        coverage(report, provider, operation, state, reason=exc.code, record_id=record_id)
        return []
    coverage(report, provider, operation, "ok" if results else "empty",
             count=len(results), record_id=record_id)
    return results


def final_status(report):
    coverage_rows = report["coverage"]
    attempted = [c for c in coverage_rows if c["called"]]
    if not attempted:
        return "not_called"
    if all(c["status"] == "source_error" for c in attempted):
        return "source_error"
    if any(c["status"] in ("source_error", "not_called") for c in coverage_rows):
        return "partial"
    if not report["records"]:
        return "empty"
    if report["operation"] == "research" and not report["claims"] and report.get("answer_scope") != "bibliography_requested":
        return "partial"
    return "ok"


def select_candidates(plan, rows, target):
    merged = reconcile(rows)
    if target:
        candidates = [r for r in merged if r.get(target[0]) == target[1]]
    elif plan.get("framework_phrase"):
        # The arXiv adapter checked the author abstract. Bibliographic fallbacks
        # must instead identify both the software and the topic in their title.
        phrase = framework_pattern(plan["framework_phrase"])
        candidates = [r for r in merged if _eligible_work(r) and
                      (r["provider"] == "arxiv" or (phrase.search(r["title"]) and
                       matches_framework_topic(plan["framework_terms"], r["title"])))]
        candidates.sort(key=lambda r: (r["provider"] != "arxiv", min(r["source_ranks"].values())))
    elif plan.get("named_paper"):
        key = research_routes.title_key(plan["named_paper"])
        kinds = {"publication"} if plan.get("exclude_reviews") else {"publication", "review"}
        candidates = [r for r in merged if r.get("kind") in kinds
                      and research_routes.title_key(r.get("title", "")) == key]
    else:
        candidates = interpret.ranked(plan, merged)
    for year_key, below in (("year_from", True), ("year_to", False)):
        bound = plan.get(year_key)
        if bound is not None:
            candidates = [r for r in candidates if str(r.get("year")).isdigit()
                          and (int(r["year"]) >= bound if below else int(r["year"]) <= bound)]
    return merged, candidates


def _represent_years(records, years):
    """Keep the best candidate for each requested publication year before alternatives."""
    wanted = {str(y) for y in years}
    records = [r for r in records if str(r.get("year")) in wanted]
    first = [next((r for r in records if str(r.get("year")) == str(year)), None) for year in years]
    first = [r for r in first if r is not None]
    return first + [r for r in records if r not in first]


def _eligible_work(record):
    return (record.get("kind") not in ("dataset", "software", "retraction", "correction")
            and not record.get("identity_conflict") and record.get("integrity", "unknown") == "unknown")


def _shared_secondary_id(left, right):
    return any(left.get(key) and left[key] == right.get(key) for key in ("pmcid", "pmid", "eric"))


class Engine:
    def __init__(self, profile="free-only", library=None):
        if profile not in ("offline", "free-only"):
            raise ValueError("Unknown profile")
        self.profile = profile
        self.library = library
        self._evidence = OrderedDict()
        self._lock = Lock()
        self._claim_retries = ClaimRetryHistory()

    def sources_status(self, source=None, details=False, intent=None):
        directory = catalog.entries()
        report = dict(schema_version="1", operation="sources", status="ok", profile=self.profile,
                      sources={}, reviewed_at="2026-11-28")
        selected = {}
        if intent is not None:
            if source is not None or not isinstance(intent, str) or intent not in TASKS:
                return dict(report, status="invalid_input", intents=list(TASKS),
                            gaps=["Choose one known intent or one source."])
            task = TASKS[intent]
            report.update(intent=intent, workflow=task.workflow)
            for operation in task.operations:
                key, method = operation.split(".")
                selected.setdefault(key, []).append(method)
        elif source is not None:
            key = catalog.source_id(source, directory)
            if key is None:
                return dict(report, status="invalid_input", gaps=["Unknown source ID. List sources to see available IDs."])
            selected[key] = directory[key]["operations"]
        else:
            selected = {key: entry["operations"] for key, entry in directory.items()}
            report["intents"] = list(TASKS)

        for key, methods in selected.items():
            entry = directory[key]
            result = dict(name=entry["name"], docs_url=entry["docs_url"], status=catalog.status(entry),
                          capabilities=list(methods))
            if source is not None or details or intent is not None or key in REGISTRY:
                if intent is None or details:
                    result = dict(entry, **result)
                else:
                    result["terms_url"] = entry["terms_url"]
                subset = {}
                for method in methods:
                    op = entry["operations"][method]
                    if intent is not None and not details:
                        fields = ["example", "identifiers", "status", "delivery"]
                        if op["status"] != "verified_default":
                            fields += ["access", "note"]
                        descriptor = {field: op[field] for field in fields if field in op}
                    else:
                        descriptor = op
                    subset[method] = dict(descriptor, query_guidance=for_operation(key, method, op))
                result["operations"] = subset
            report["sources"][key] = result
        return report

    def catalog(self, source, method, value="", *, profile=None, limit=3, dry_run=False):
        effective = self.profile if profile is None else profile
        if self.profile == "offline" and effective != "offline":
            effective = "offline"
        return catalog.lookup(source, method, value, profile=effective, limit=limit, dry_run=dry_run)

    def read_evidence(self, run_id, evidence_id):
        with self._lock:
            evidence = self._evidence.get(run_id, {}).get(evidence_id)
        return dict(schema_version="1", operation="read_evidence", status="ok" if evidence else "not_found",
                    run_id=run_id, evidence=evidence)

    @use_run_deposits()
    def research(self, question, *, query_en=None, limit=5, profile=None, identifier=None,
                 dry_run=False, budget_seconds=None):
        report = self._run("research", question, query_en, limit, profile, identifier, dry_run,
                           budget_seconds=budget_seconds)
        if budget_seconds is not None:
            stopped = [row for row in report["coverage"] if row["reason"] == "time_budget_exhausted"]
            if stopped:
                operations = ", ".join(dict.fromkeys(
                    f"{row['provider']}.{row['operation']}" + (f" ({row['record_id']})" if row.get("record_id") else "")
                    for row in stopped))
                if report["plan"].get("language") == "ru":
                    gap = f"Лимит поиска {budget_seconds} с. Не завершены проверки: {operations}."
                else:
                    gap = f"Search budget of {budget_seconds} s. Checks left unfinished: {operations}."
                report["gaps"].append(gap)
                if report["status"] != "needs_clarification":
                    report["status"] = "partial"
        return _with_answer_context(report)

    def search(self, question, *, query_en=None, limit=5, profile=None, identifier=None, dry_run=False):
        return self._run("search", question, query_en, limit, profile, identifier, dry_run)

    def resolve(self, identifier, *, profile=None):
        return self._run("resolve", identifier, None, 1, profile, identifier, False)

    @use_run_deposits()
    def verify_claim(self, claim, doi, *, locator=None, profile=None):
        """Compare one public statement with the licensed text of one exact DOI."""
        return _with_answer_context(self._article_check("verify_claim", claim, doi, profile, locator=locator))

    def read_table(self, doi, *, row=None, column=None, table=None, profile=None):
        """List labelled tables or return a single cell with its original axes."""
        return _with_answer_context(self._article_check("read_table", "Table lookup", doi, profile,
                                                        row=row, column=column, table=table))

    def _article_check(self, operation, question, doi, profile, *, locator=None, row=None,
                       column=None, table=None):
        effective = self.profile if profile is None else profile
        target = parse_id(doi)
        empty = dict(schema_version="1", operation=operation, status="invalid_input", question=None,
                     profile=effective, checked_at=now(), coverage=[], records=[], claims=[], gaps=[], evidence=[],
                     http_requests=0)
        if operation == "verify_claim":
            empty["verdict"] = "insufficient"
        if (effective not in ("offline", "free-only") or not target or target[0] != "doi"
                or not isinstance(question, str) or not 1 <= len(question.strip()) <= 1500
                or any(s is not None and (not isinstance(s, str) or not 1 <= len(s.strip()) <= 300)
                       for s in (locator, row, column, table)) or (row is None) != (column is None)):
            return dict(empty, gaps=["Supply one DOI and a public claim or matching row and column labels."])
        if self.profile == "offline" and effective != "offline":
            return dict(empty, profile="offline", status="not_called", gaps=["Offline profile."])
        values = (question, doi, locator, row, column, table)
        if any(privacy.requires_offline(v) for v in values):
            effective = "offline"
        if effective != "offline" and privacy.private_input(*values):
            return dict(empty, status="needs_clarification", clarification=privacy.clarify(question))

        def check():
            return self._check_article_source(operation, question, target[1], effective,
                                              locator=locator, row=row, column=column, table=table)

        if operation == "verify_claim" and effective == "free-only":
            return self._claim_retries.check(target[1], question, locator, check)
        return check()

    @bounded_run
    def _check_article_source(self, operation, question, doi, effective, *, locator, row, column, table):
        deadline = run_deadline()
        report = self.resolve(doi, profile=effective)
        report.update(operation=operation, question=question.strip(), doi=doi)
        report["plan"]["language"] = "ru" if re.search("[а-яё]", question, re.I) else "en"
        if operation == "verify_claim":
            report["verdict"] = "insufficient"
        if effective == "offline":
            return dict(report, status="partial", reason="offline_metadata_only")
        matches = [r for r in report["records"] if r.get("doi") == doi]
        if len(matches) != 1 or matches[0].get("identity_conflict"):
            return dict(report, status="partial", reason="exact_record_unavailable",
                        gaps=[*report["gaps"], "An unambiguous matching DOI record is required."])
        record = matches[0]
        if record["integrity"] != "unknown" or record["kind"] in ("correction", "retraction", "dataset", "software"):
            return dict(report, status="partial", reason="check_record_and_editorial_notices",
                        gaps=[*report["gaps"], "Check the record type, version and linked editorial notices."])
        if not record.get("pmcid"):
            ids = invoke(report, "pmc", "resolve_doi", lambda: sources.pmc_id(doi), deadline, record["record_id"])
            if len(ids) == 1:
                record["pmcid"] = ids[0]
        if not record.get("pmcid") and not (operation == "verify_claim" and record.get("licensed_abstract_available")):
            return dict(report, status="partial", reason="archive_copy_unavailable",
                        gaps=[*report["gaps"], "No matching archived article could be identified."])
        passages = self._passages(report, record, deadline, allow_abstract=operation == "verify_claim")
        self._claim_retries.observe_text(report, record.get("doi"), passages)
        if not passages:
            stopped = report["coverage"][-1].get("reason")
            if stopped in {"editorial_notice", "identity_mismatch"}:
                return dict(report, status="partial", reason=stopped, gaps=[*report["gaps"],
                            "The reader found an editorial notice or an identity conflict. Check the original version."])
            return dict(report, status="partial", reason="licensed_text_unavailable",
                        gaps=[*report["gaps"], "No eligible article text was available. See coverage for the source response."])
        incomplete_editorial_check = any(c["provider"] == "crossref" and
                                        c["status"] in ("not_called", "source_error") for c in report["coverage"])
        if incomplete_editorial_check:
            report["gaps"].append("Crossref editorial updates could not be checked in this run.")
        if operation == "verify_claim":
            decision = claim_check.assess(question, record, passages, locator=locator)
            selected = decision.pop("evidence")
            report.update(decision)
            if decision["verdict"] == "insufficient":
                report["gaps"].append(decision["explanation"])
            report["status"] = "partial" if decision["verdict"] == "insufficient" or incomplete_editorial_check else "ok"
        else:
            headings = article_tables.headings(passages)
            report["available_tables"] = [h for h in headings if not table or h["label"].casefold().rstrip(".")
                                          == table.strip().casefold().rstrip(".")]
            if row is None:
                report["status"] = "ok" if report["available_tables"] and not incomplete_editorial_check else "partial"
                if not report["available_tables"]:
                    report["gaps"].append("No eligible labelled tables matched.")
                return report
            selected = article_tables.select_cell(passages, row, column, table)
            if len(selected) != 1:
                reason = "ambiguous_cell" if selected else "cell_not_found"
                return dict(report, status="partial", reason=reason, gaps=[*report["gaps"],
                            "Match exactly one table, row and column. Inspect available_tables for labels."])
            report["cell"] = selected[0]["table"]
            report["status"] = "partial" if incomplete_editorial_check else "ok"
        for item in selected:
            self._add_evidence(report, record, item)
        report["counts"]["passages_used"] = len(report["evidence"])
        self._remember(report)
        return report

    @bounded_run
    def _run(self, operation, question, query_en, limit, profile, identifier, dry_run, *, budget_seconds=None,
             stage_archive=None):
        effective = self.profile if profile is None else profile
        report = dict(schema_version="1", version=__version__, run_id=uuid.uuid4().hex, operation=operation,
                      checked_at=now(), profile=effective, status="invalid_input", question=None, plan={},
                      clarification=None, records=[], claims=[], evidence=[], coverage=[], gaps=[])
        if budget_seconds is not None and not valid_budget(budget_seconds):
            report["gaps"].append(f"budget_seconds must be a whole number from 1 to {MAX_RUN_SECONDS}.")
            return report
        if not isinstance(question, str) or not 1 <= len(question.strip()) <= 1500:
            report["gaps"].append("Укажите вопрос длиной от 1 до 1500 символов.")
            return report
        if query_en is not None and (not isinstance(query_en, str) or not 1 <= len(query_en.strip()) <= 400):
            report["gaps"].append("Английский поисковый запрос должен содержать от 1 до 400 символов.")
            return report
        if type(limit) != int or not 1 <= limit <= 10 or effective not in ("free-only", "offline"):
            report["gaps"].append("Допустимы 1–10 результатов и профиль free-only или offline.")
            return report
        if self.profile == "offline" and effective != "offline":
            report.update(status="not_called", profile="offline")
            report["gaps"].append("Владелец процесса разрешил только локальный поиск.")
            return report
        if any(privacy.requires_offline(value) for value in (question, query_en, identifier)):
            effective = report["profile"] = "offline"
        if effective != "offline" and privacy.private_input(question, query_en, identifier):
            report.update(status="needs_clarification", clarification=privacy.clarify(question))
            return report
        report["question"] = question.strip()
        en = not bool(re.search("[а-яё]", question, re.I))
        def tr(ru, english):
            return english if en else ru
        if identifier is None and operation in ("research", "search"):
            pair = research_routes.replication_plan(question, query_en)
            if pair is not None:
                return research_routes.paired_report(report, pair, limit=limit, dry_run=dry_run,
                                                     library=self.library, invoke=invoke, coverage=coverage)
        topic_question = question
        target = parse_id(identifier if identifier is not None else question)
        nct_tokens = re.findall(r"\bNCT[\w-]+\b", question + " " + str(identifier or ""), re.I)
        if nct_tokens and (len(set(t.upper() for t in nct_tokens)) != 1
                           or any(not re.fullmatch(r"NCT\d{8}", t, re.I) for t in nct_tokens)):
            report.update(status="needs_clarification", clarification=tr(
                "Укажите один регистрационный номер испытания в формате NCT и восемь цифр.",
                "Which trial registration should I check? Please provide one NCT ID with eight digits."))
            return report
        if identifier is None and not target:
            ids, clean = references_in(question)
            if len(ids) > 1:
                if operation == "research" and compares_dois(ids, clean):
                    if limit < 2:
                        return dict(report, status="needs_clarification", clarification=tr(
                            "Для сравнения двух работ укажите limit не меньше 2.",
                            "Use a limit of at least two to compare both papers."))
                    return self._compare_dois(report, [value for _, value in ids], clean, query_en, limit, dry_run)
                report.update(status="needs_clarification", clarification=tr(
                    "Какой из указанных источников проверить первым?", "Which cited source should I check first?"))
                return report
            if ids:
                target, topic_question = ids[0], clean or question
        catalog_identifier = isinstance(identifier, str) and bool(re.fullmatch(r"NCT\d{8}|arXiv:\s*\d{4}\.\d{4,5}(?:v\d+)?", identifier, re.I))
        if identifier is not None and not target and not catalog_identifier:
            report["gaps"].append("Ожидается DOI, PMID, PMCID или номер ERIC.")
            return report
        routed_question = question + " " + identifier if catalog_identifier and identifier not in question else question
        try:
            specific = None if target else catalog_routing.route(routed_question, catalog.entries())
        except Clarification as exc:
            if not catalog_identifier:
                report.update(status="needs_clarification", clarification=str(exc))
                return report
            specific = None
        inferred_route = specific
        if catalog_identifier and not specific:
            specific = catalog_routing.route(identifier)
        if specific and specific[1] in catalog.entries().get(specific[0], {}).get("operations", {}):
            result = self.catalog(*specific, profile=effective, limit=limit, dry_run=dry_run)
            result.update(run_id=report["run_id"], question=report["question"], operation=operation,
                          plan=dict(providers=[specific[0]], language="en" if en else "ru", dry_run=dry_run),
                          answer_scope="catalog_record", clarification=result.get("clarification"))
            if result["coverage"][0]["reason"] == "specify_one_ISO3_country":
                result.update(status="needs_clarification", clarification=tr(
                    "Уточните одну страну для этого значения. Можно указать её название или трёхбуквенный код.",
                    "Which one country should I use? Its name or three-letter code is enough."))
            if catalog_identifier and result["status"] == "ok" and not inferred_route:
                result["status"] = "partial"
                result["gaps"].append(tr("Подтверждена запись реестра. Для вывода об эффекте нужен первоисточник.",
                                         "The registry record was verified. An effect claim requires evidence from the primary study."))
            if self.library:
                result["gaps"].append(tr("Специализированная запись доступна в этом отчёте. "
                    "Локальная библиотека хранит библиографию.", "This specialist record is in the report. "
                    "The local library stores bibliographic metadata."))
            return result
        named = research_routes.named_paper(topic_question) if operation == "research" and not target else None
        plan = interpret.plan(named[1] if named else topic_question, query_en)
        if named:
            # Search for the cited work; match the question's outcome in its prose.
            plan.update(named_paper=named[0], search_query=named[0], question=topic_question)
        if target and (operation == "resolve" or parse_id(question) or not plan["query_terms"]):
            plan["clarification"] = None
        topic = question + " " + plan["search_query"]
        providers = routes(plan["kind"], target, topic)
        framework = None
        if effective != "offline" and not (target or named or plan["compared_publication_years"]):
            framework = framework_query(topic_question, plan["search_query"], query_en)
        if framework:
            name, terms, hint_note = framework.name, framework.terms, framework.hint_note
            providers = list(dict.fromkeys(["arxiv", *routes("publication", None, topic)]))
            if hint_note:
                plan["framework_hint_note"] = hint_note
            plan.update(framework_phrase=name, framework_terms=terms, kind="publication", discovery_only=False,
                        search_query=" ".join([f'"{name}"', *terms]), fallback_providers=providers[1:])
        if not target:
            report["additional_sources"] = suggestions(topic)
        plan.update(providers=providers, identifier=target[1] if target else None,
                    limit=limit, candidates_per_provider=max(12, 2 * limit),
                    selection="abstract-phrase-and-topic" if framework else "context-and-title+rrf-v2", dry_run=dry_run)
        report["plan"] = plan
        years = plan.get("compared_publication_years") if not target and plan["kind"] == "publication" else None
        method = "resolve" if target else "search"
        if plan.get("framework_hint_note") == "multiple_work_ids":
            report["status"] = "invalid_input"
            report["gaps"].append(tr(
                "В query_en перечислены идентификаторы разных работ. Для тематического поиска повторите "
                "исходный вопрос с названием программы и предметными условиями в query_en. "
                "Каждую известную работу проверьте отдельно по её идентификатору.",
                "query_en lists identifiers of different papers. For topic discovery, repeat the original question "
                "with the software name and requested subject terms in query_en. Look up each known paper separately by ID."))
            for provider in providers:
                coverage(report, provider, method, "not_called", reason="multiple_work_ids_in_query_hint")
            return report
        if plan["clarification"]:
            report.update(status="needs_clarification", clarification=plan["clarification"])
            return report
        if dry_run:
            report["status"] = "ok"
            for p in providers:
                coverage(report, p, method, "not_called", reason="dry_run")
            return report

        deadline = run_deadline()
        rows = []
        if effective == "offline":
            for p in providers:
                coverage(report, p, method, "not_called", reason="offline")
            try:
                saved, stamp, truncated = shelf.read(self.library, target)
            except (OSError, sqlite3.Error, ValueError):
                coverage(report, "local_library", method, "source_error", reason="library_unreadable")
                report["status"] = "source_error"
                return report
            coverage(report, "local_library", method, "ok" if saved else "empty", count=len(saved))
            report["snapshot_at"] = stamp
            report["gaps"].append(tr("Офлайн. В библиотеке хранятся только библиографические сведения.",
                                         "Offline. The local library contains bibliographic records only."))
            if truncated:
                report["gaps"].append(f"Поиск ограничен последними {shelf.MAX_OFFLINE_ROWS} записями.")
            # Recency in the local library is not a provider's relevance ranking.
            rows = [(record, 1) for record in saved]
        else:
            for p in providers:
                if target:
                    request = lambda p=p: sources.resolve(p, target[1])
                elif framework and p != "arxiv":
                    request = lambda p=p: sources.search(p, plan["search_query"].replace('"', ''), max(12, 2 * limit), "publication")
                elif p == "crossref" and years:
                    for year in years:
                        request = lambda year=year: sources.search_journal_titles(
                            plan["search_query"], max(12, 2 * limit), year=year)
                        page = invoke(report, p, "search", request, deadline)
                        rows.extend((record, rank) for rank, record in enumerate(page, 1))
                    continue
                elif p == "crossref" and named:
                    request = lambda: sources.search_journal_titles(named[0], max(12, 2 * limit))
                elif p == "europe_pmc" and plan.get("fair_item") and not query_en:
                    request = lambda: sources.search("europe_pmc", plan["search_query"], max(12, 2 * limit),
                                                     plan["kind"], foundational=True)
                else:
                    request = lambda p=p: sources.search(p, plan["search_query"], max(12, 2 * limit), plan["kind"])
                page = invoke(report, p, method, request, deadline)
                rows.extend((record, rank) for rank, record in enumerate(page, 1))
                if framework and p == "arxiv" and select_candidates(plan, rows, target)[1]:
                    break
                if stage_archive and p == "europe_pmc" and any(r.get("pmcid") for r in page):
                    # An exact archived copy is available. Read it before the supplemental
                    # registry lookup; the final records still govern release of the text.
                    _, matched = select_candidates(plan, rows, target)
                    if matched:
                        stage_archive(report, matched[0])
        merged, candidates = select_candidates(plan, rows, target)
        if named and len(candidates) > 1:
            return dict(report, status="needs_clarification", records=candidates[:limit], clarification=tr(
                "У нескольких работ совпадает название. Укажите DOI нужной публикации.",
                "Several works have this title. Which DOI identifies the intended publication?"))
        alternate = plan.get("fallback_query")
        titles = research_terms.pavement_titles(set(plan.get("query_terms", ()))) if operation == "research" else None
        title_search = titles and not any(r.get("licensed_abstract_available") for r in candidates[:3])
        if ((title_search or (alternate and not candidates)) and effective != "offline" and not target and
                any(c["provider"] == "crossref" and c["status"] in ("ok", "empty") for c in report["coverage"])):
            if title_search:
                page = invoke(report, "crossref", "search_journal_titles",
                              lambda: sources.search_journal_titles(titles, plan["candidates_per_provider"]), deadline)
            else:
                page = invoke(report, "crossref", "search_alternate",
                              lambda: sources.search("crossref", alternate, plan["candidates_per_provider"], plan["kind"]),
                              deadline)
            rows.extend((record, rank) for rank, record in enumerate(page, 1))
            merged, candidates = select_candidates(plan, rows, target)

        if (operation == "research" and framework and framework.name_only_question and framework.terms
                and not candidates and attempts() < MAX_RUN_ATTEMPTS and time.monotonic() < request_deadline(deadline)
                and all(c["status"] in ("ok", "empty") for c in report["coverage"])
                and any(c["provider"] == "arxiv" and c["operation"] == "search" and c["status"] == "empty"
                        for c in report["coverage"])):
            broad = f'"{framework.name}"'
            page = invoke(report, "arxiv", "search_original_name",
                          lambda: sources.search("arxiv", broad, plan["candidates_per_provider"], "publication"), deadline)
            rows.extend((record, rank) for rank, record in enumerate(page, 1))
            merged, candidates = select_candidates(plan, rows, target)
            report["framework_name_fallback"] = dict(
                query=broad, strict_query=plan["search_query"], query_en=query_en, unverified_terms=framework.terms,
                coverage=[{k: c[k] for k in ("provider", "operation", "status", "n_received", "reason", "called")}
                          for c in report["coverage"]])
            outcome = report["coverage"][-1]
            if candidates:
                gap = tr(f"Отдельный поиск по названию {broad} дал только материалы для ручной проверки.",
                         f"The separate name-only search for {broad} returned leads for manual review only.")
            elif outcome["status"] in ("ok", "empty"):
                gap = tr(f"Дополнительный поиск по названию {broad} тоже не дал подходящих записей.",
                         f"The separate name-only search for {broad} yielded no eligible records either.")
            else:
                gap = tr(f"Дополнительный поиск по названию {broad} не удалось завершить.",
                         f"The separate name-only search for {broad} could not be completed.")
            report["gaps"].append(gap + " " + tr(
                f"Соответствие уточнениям английской подсказки «{query_en}» не установлено.",
                f"The conditions in the English search hint “{query_en}” remain unverified."))
        if self.library and effective != "offline" and rows:
            try:
                shelf.save(self.library, [row for row, _ in rows], report["checked_at"])
            except (OSError, sqlite3.Error):
                report["gaps"].append(tr("Локальная библиотека недоступна для записи.",
                                         "The local library could not be updated."))
        if years:
            candidates = _represent_years(candidates, years)
        if operation == "research" and framework:
            abstract_matches = {row["native_id"]: row["abstract_match"] for row, _ in rows if row.get("abstract_match")}
            phrase = framework_pattern(framework.name)
            # Hint words remain unverified when the search uses only the original name.
            terms = [] if report.get("framework_name_fallback") else framework.terms
            priorities = {rid: framework_passage_priority(p["text"], phrase, terms)
                          for rid, p in abstract_matches.items()}
            candidates.sort(key=lambda r: -priorities.get(r.get("native_id"), 0))
        report["records"] = candidates[:limit]
        if any(r.get("identity_conflict") for r in report["records"]):
            report["gaps"].append(tr("Расхождение идентификаторов в индексах. Проверьте версии на страницах источников.",
                                         "The indexes disagree on identifiers. Check the versions at the source."))
        if operation == "research" and not target and plan.get("discovery_only"):
            report["answer_scope"] = "bibliography_requested"
        if operation == "research" and framework and report["records"]:
            report["review_passages"] = [
                dict(abstract_matches[r["native_id"]], record_id=r["record_id"], read_scope="abstract_passage",
                     section="Abstract", license="CC0 1.0",
                     reading_hint="check_reported_use" if priorities[r["native_id"]] else None)
                for r in report["records"] if r.get("native_id") in abstract_matches
            ]
            if report["review_passages"]:
                report["passage_gap"] = tr(
                    "Проверьте в авторской аннотации, тот ли это инструмент и использовали ли его "
                    "авторы при запрошенных условиях. Другие записи могут содержать только библиографию.",
                    "Check the author abstract for the tool’s identity and actual use under the requested "
                    "conditions. Other records may contain bibliographic metadata only.")
            else:
                report["passage_gap"] = tr(
                    "Доступны карточки. Нужен авторский фрагмент, связывающий инструмент с запрошенным применением.",
                    "Only bibliographic records are available. A passage linking the tool to the requested use is missing.")
            report["gaps"].append(report["passage_gap"])
        elif operation == "research" and effective != "offline" and not report.get("answer_scope"):
            # Inspect a few alternatives when the top card lacks a usable passage.
            record_limit = limit if years else max(limit, 3)
            report["records"] = candidates[:record_limit]
            if title_search and len(candidates) > record_limit and not any(
                    r.get("licensed_abstract_available") for r in report["records"]):
                readable = next((r for r in candidates[record_limit:] if r.get("licensed_abstract_available")), None)
                if readable:
                    report["records"][-1] = readable
            self._read(report, deadline)
            supported = {e["record_id"] for e in report["evidence"]}
            leads = {p["record_id"] for p in report.get("review_passages", [])}
            ordered = sorted(report["records"], key=lambda r: (
                r["record_id"] not in supported, r["record_id"] not in leads))
            report["records"] = (_represent_years(ordered, years) if years else ordered)[:limit]
            if leads:
                selected_ids = {r["record_id"] for r in report["records"]}
                report["review_passages"] = [p for p in report["review_passages"] if p["record_id"] in selected_ids]
        if not report["records"]:
            if framework and not query_en and any(re.search("[а-яё]", t, re.I) for t in plan["framework_terms"]):
                report["gaps"].append("В запросе к индексам остались русские предметные слова. Передайте query_en "
                                      "с названием инструмента, объектом, условиями и показателем по-английски.")
            if any(c["status"] in ("ok", "empty") for c in report["coverage"]):
                report["gaps"].append(tr("В просмотренной выборке нет подходящей записи.",
                                         "No matching record was found in the retrieved sample."))
            else:
                report["gaps"].append(tr("Получить выдачу от источников не удалось.",
                                         "No source returned search results."))
        elif (operation == "research" and effective != "offline" and not report["claims"] and not report.get("passage_gap")
              and report.get("answer_scope") != "bibliography_requested"):
            reads = [c for c in report["coverage"] if c["operation"] == "read_passages"]
            if any(c["status"] == "ok" for c in reads):
                gap = tr("Среди прочитанных фрагментов не найдено подтверждения с нужными условиями.",
                         "None of the retrieved passages established an answer under the requested conditions.")
            elif reads:
                reasons = ", ".join(sorted({c["reason"] or c["status"] for c in reads}))
                gap = tr("Не удалось получить пригодный фрагмент", "No usable passage was retrieved") + f" ({reasons})."
            else:
                gap = tr("Для проверенных карточек не найден источник с доступным для чтения фрагментом.",
                         "No eligible passage source was identified for the records checked.")
            report["passage_gap"] = gap
            report["gaps"].append(gap)
            if plan.get("untranslated_terms"):
                report["gaps"].append(tr("Не удалось связать с фрагментом все термины исходного вопроса",
                                        "Some original question terms could not be matched to the passage")
                                      + " — " + ", ".join(plan["untranslated_terms"]) + ".")
        if plan["kind"] in ("dataset", "software") and report["records"] and re.search(
                r"\b(?:open(?:ly)?|free(?:ly)?|открыт\w*|бесплатн\w*)\b", question, re.I):
            report["unverified_file_access"] = True
            report["gaps"].append(tr("Найдены карточки-кандидаты. Доступ к файлам и лицензия самого объекта требуют проверки.",
                                         "These are candidate records. File availability and the object's own license still need verification."))
        report["counts"] = dict(received=len(rows), unique=len(merged), selected=len(report["records"]),
                                passages_used=len(report["evidence"]))
        report["status"] = final_status(report)
        if effective == "offline":
            report["status"] = ("partial" if operation == "research" and
                                report.get("answer_scope") != "bibliography_requested" else "ok") if candidates else "empty"
        if report["status"] == "ok" and report.get("unverified_file_access"):
            report["status"] = "partial"
        if years:
            missing = [str(year) for year in years if all(str(r.get("year")) != str(year) for r in report["records"])]
            if missing:
                report["gaps"].append(tr("Среди выбранных записей отсутствуют публикации за ",
                                         "The selected records do not cover publication years ") + ", ".join(missing) + ".")
            if operation == "research" and report.get("answer_scope") != "bibliography_requested":
                findings = {claim["record_id"] for claim in report["claims"] if claim["evidence_ids"]}
                covered = {str(r["year"]) for r in report["records"] if r["record_id"] in findings}
                unconfirmed = [year for year in years if str(year) not in covered]
                if unconfirmed:
                    report["missing_evidence_years"] = unconfirmed
                    report["gaps"].append(tr("Нет подтверждённого фрагментом результата для публикаций за ",
                                             "No cited finding for publications from ") + ", ".join(map(str, unconfirmed)) + ".")
            if (missing or report.get("missing_evidence_years")) and report["status"] == "ok":
                report["status"] = "partial"
        return report

    def _compare_dois(self, report, dois, topic, query_en, limit, dry_run):
        """Read each work in turn, then release evidence after cross-checking identities."""
        deadline = run_deadline()
        plan = interpret.plan(topic, query_en)
        plan.update(comparison_dois=dois, identifier=None, providers=routes("publication", ("doi", dois[0]), topic),
                    limit=limit, dry_run=dry_run, clarification=None)
        report.update(plan=plan, answer_scope="individual_studies")
        received = 0
        staged = {}
        online = not dry_run and report["profile"] != "offline"
        mirror_attempted = False

        def stage_text(local_report, record):
            nonlocal mirror_attempted
            key = (record["record_id"], record.get("pmcid"))
            if key in staged or not _eligible_work(record):
                return
            if not record.get("pmcid") and not record.get("licensed_abstract_available"):
                return
            if any(peer.get("doi") != record.get("doi") and _shared_secondary_id(peer, record)
                   for peer in report["records"]):
                return
            start = len(local_report["coverage"])
            staged[key] = self._passages(local_report, record, deadline, allow_mirror=not mirror_attempted)
            mirror_attempted |= any(row["provider"] == "pmc" for row in local_report["coverage"][start:])

        for index, doi in enumerate(dois):
            with reserve_for_second_study(online and index == 0):
                result = self._run("resolve", doi, None, 1, report["profile"], doi, dry_run,
                                   stage_archive=stage_text if online else None)
                report["coverage"].extend(dict(row, record_id="doi:" + doi) for row in result["coverage"])
                report["records"].extend(result["records"])
                received += result.get("counts", {}).get("received", 0)
                if result.get("snapshot_at"):
                    report["snapshot_at"] = max(report.get("snapshot_at", ""), result["snapshot_at"])
                if len(report["records"]) == 2:
                    left, right = report["records"]
                    if _shared_secondary_id(left, right):
                        left["identity_conflict"] = right["identity_conflict"] = True
                if not online or not result["records"]:
                    continue
                stage_text(report, result["records"][0])
        if dry_run:
            return dict(report, status="ok")
        if online:
            self._read(report, deadline, staged=staged)
            if any(row["reason"] in ("study_time_budget_exhausted", "study_request_budget_exhausted")
                   for row in report["coverage"]):
                report["gaps"].append(
                    f"Часть проверок DOI {dois[0]} пропущена, чтобы оставить ресурс второй работе."
                    if plan["language"] == "ru" else
                    f"Some checks of DOI {dois[0]} were unfinished to reserve time and requests for the other work.")
        report["counts"] = dict(received=received, unique=len(report["records"]), selected=len(report["records"]),
                                passages_used=len(report["evidence"]))
        report["status"] = final_status(report)
        if report["records"] and len({e["record_id"] for e in report["evidence"]}) != len(dois):
            report["status"] = "partial"
        elif report["profile"] == "offline" and not report["records"] and not any(
                row["status"] == "source_error" for row in report["coverage"]):
            report["status"] = "empty"
        return report

    def _read(self, report, deadline, *, staged=None):
        plan = report["plan"]
        opened = lookups = 0
        looked_up_titles = set()
        represented_versions = set()
        tried_pmc_copy = False
        for record in report["records"]:
            if opened >= 3 or len(report["claims"]) >= min(plan["limit"], 3):
                break
            if not _eligible_work(record):
                continue
            versions = {record["doi"]} if record.get("doi") else set()
            for link in record.get("relations", []):
                relation = re.sub(r"[-_ ]", "", str(link.get("type", ""))).lower()
                if relation in ("ispreprintof", "haspreprint", "isversionof", "hasversion"):
                    linked = parse_id(link.get("id"))
                    if linked and linked[0] == "doi":
                        versions.add(linked[1])
            if versions & represented_versions:
                continue
            # An additional exact crosswalk can locate the open copy of a search hit.
            title = " ".join(re.findall(r"\w+", record["title"].casefold()))
            if (not record.get("pmcid") and record.get("doi") and lookups < 2
                    and not plan["identifier"] and not plan.get("comparison_dois") and title not in looked_up_titles):
                looked_up_titles.add(title)
                lookups += 1
                doi = record["doi"]
                more = invoke(report, "europe_pmc", "resolve", lambda: sources.resolve("europe_pmc", doi),
                              deadline, record["record_id"])
                match = next((r for r in more if r.get("doi") and r["doi"].lower() == doi
                              and compatible(record, r) and r.get("pmcid")), None)
                if match:
                    record.update(pmcid=match["pmcid"], pmid=match.get("pmid"),
                                  integrity=match.get("integrity") or record["integrity"])
                    origin = {"provider": "europe_pmc", "url": match["source_url"]}
                    if origin not in record["origins"]:
                        record["origins"].append(origin)
            if (not record.get("pmcid") and not record.get("licensed_abstract_available")) or record["integrity"] != "unknown":
                continue
            opened += 1
            if staged is None:
                passages = self._passages(report, record, deadline, allow_mirror=not tried_pmc_copy)
                if report["coverage"][-1]["provider"] == "pmc":
                    tried_pmc_copy = True
            else:
                passages = staged.get((record["record_id"], record.get("pmcid")), [])
            self._claim_retries.observe_text(report, record.get("doi"), passages)
            for table in article_tables.headings(passages):
                report.setdefault("available_tables", []).append(dict(table, doi=record.get("doi")))
            # Row and column labels are coordinates, not a sentence asserting an effect.
            prose = (p for p in passages if p.get("kind") != "table_cell")
            best = interpret.select_evidence(plan, record, prose)
            if best is None:
                terms = plan["evidence_terms"]
                leads = claim_check.review_passages(terms, record, passages,
                                                    related=research_terms.related_measurements(terms))
                if not leads and plan.get("comparison_dois") and plan["query_terms"] != terms:
                    # A short translated query can locate a passage to inspect, but cannot prove the claim.
                    leads = claim_check.review_passages(plan["query_terms"], record, passages)
                if leads:
                    report.setdefault("review_passages", []).extend(leads)
                continue
            represented_versions.update(versions)
            self._add_evidence(report, record, best)
        self._remember(report)

    def _passages(self, report, record, deadline, allow_mirror=True, allow_abstract=True):
        passages = []
        if record.get("pmcid"):
            passages = invoke(report, "europe_pmc", "read_passages",
                              lambda: sources.read_passages(record["pmcid"], expected_doi=record.get("doi")),
                              deadline, record["record_id"])
            if (not passages and allow_mirror and report["coverage"][-1]["reason"] in
                    ("timeout", "unavailable", "fulltext_unavailable", "full_text_unavailable")):
                passages = invoke(report, "pmc", "read_passages",
                                  lambda: sources.read_pmc_copy(record["pmcid"], expected_doi=record.get("doi")),
                                  deadline, record["record_id"])
            if report["coverage"][-1]["reason"] in {"editorial_notice", "identity_mismatch"}:
                return []
        if not passages and allow_abstract and record.get("licensed_abstract_available") and record.get("doi"):
            passages = run_deposit(record["doi"])
            if passages:
                coverage(report, "crossref", "read_passages", "ok", count=len(passages), record_id=record["record_id"])
                report["coverage"][-1]["retrieval"] = "same_run_deposit"
            else:
                passages = invoke(report, "crossref", "read_passages", lambda: sources.read_open_article(record["doi"]),
                                  deadline, record["record_id"])
        return passages

    def _add_evidence(self, report, record, best):
        locator = best["locator"]
        fingerprint = "\n".join([record["record_id"], locator, best["text"]])
        evid = hashlib.sha256(fingerprint.encode()).hexdigest()[:24]
        evidence = dict(best, evidence_id=evid, record_id=record["record_id"],
                        read_scope=best.get("read_scope", "fulltext_passage"), checked_at=now())
        report["evidence"].append(evidence)
        _mark_read(record, evidence)
        if report["operation"] == "research":
            summary = interpret.summarize(report["plan"], best)
            kind = best.get("kind", "excerpt" if summary == best["text"] else "paraphrase")
            report["claims"].append(dict(claim_id=f"C{len(report['claims'])+1}", text=summary,
                                         kind=kind, record_id=record["record_id"], evidence_ids=[evid],
                                         url=best["url"], locator=locator))

    def _remember(self, report):
        if report["evidence"]:
            with self._lock:
                self._evidence[report["run_id"]] = {e["evidence_id"]: e for e in report["evidence"]}
                if len(self._evidence) > 32:
                    self._evidence.popitem(last=False)
