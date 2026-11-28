"""Bounded lookup of an explicitly requested original paper and its replication."""
import re
import sqlite3
from urllib.parse import quote, urlencode

from . import library as shelf, sources
from .question import references_in
from .records import parse_id, reconcile
from .research_terms import romanized
from .source_http import run_deadline

_REPLICATION = re.compile(r"\b(?:репликаци\w*|replications?)\b", re.I)
_ORIGINAL = re.compile(r"\b(?:оригинал\w*|исходн\w*\s+(?:стать\w*|работ\w*|исследован\w*)|"
                       r"перв\w*\s+(?:работ\w*|исследован\w*|стать\w*)|original(?:\s+(?:paper|study|article|work|experiment))?)\b", re.I)
_NAME = r"[A-ZА-ЯЁÀ-ÖØ-Þ][a-zа-яёA-ZÀ-ÿ'’-]{1,45}"
_AUTHOR_SEPARATOR = r"(?:\s*,\s*(?:(?i:and|и|&)\s+)?|\s+(?i:and|и|&)\s+)"
_AUTHOR_LIST = rf"{_NAME}(?:{_AUTHOR_SEPARATOR}{_NAME})*"
_STUDY = r"(?:study|paper|article|experiment|работ(?:а|у|ой|е|ы)|стать(?:я|ю|ёй|ей|е|и)|исследовани(?:е|и|ем|я))"
_PAIR_REFERENCE = re.compile(
    rf"(?<!\w)(?:(?P<before>(?:19|20)\d{{2}})\s+)?"
    rf"(?:(?P<type>(?i:conceptual|direct|концептуальн\w*|прям\w*))\s+)?"
    rf"(?P<kind>(?i:{_STUDY}|replication|репликаци\w*))\s+"
    rf"(?:(?i:by|of|авторов)\s+)?(?P<authors>{_AUTHOR_LIST})"
    rf"(?:\s*\(\s*(?P<after>(?:19|20)\d{{2}})\s*\))?")

_NAMED_PAPER = re.compile(
    r'\b(?:paper|article|study|стать(?:я|и|е|ю)|работ(?:а|е|ы|у)|исследовани(?:е|и|я))'
    r'(?:\s+(?:entitled|titled|called|под названием))?\s+'
    r'(?:“([^”]{8,300})”|«([^»]{8,300})»|"([^"]{8,300})")', re.I)


def named_paper(question):
    """Separate a single explicitly named article from the outcome being asked about."""
    matches = list(_NAMED_PAPER.finditer(question))
    if len(matches) != 1:
        return None
    match = matches[0]
    title = next(part for part in match.groups() if part)
    return title, question[:match.start()] + " " + question[match.end():]


def title_key(value):
    return " ".join(value.casefold().split()).removesuffix(".")


def _same_name(expected, observed):
    a, b = romanized(expected), romanized(observed)
    if a == b:
        return True
    if not re.search("[а-яё]", expected, re.I):
        return False
    # Limited transcription of Germanic names in Russian and common case endings.
    variants = {a, a.replace("gei", "hei").replace("yu", "ue")}
    return any(b in (v, v.removesuffix("a"), v.removesuffix("om")) for v in variants)


def _authors(clause, text_before):
    direct = re.match(rf"\s*[,:(]?\s*(?:(?i:by|of|автор[а-я]*)\s+)?({_AUTHOR_LIST})", clause)
    preceding = re.search(rf"\b({_AUTHOR_LIST})(?:['’]s)?\s*$", text_before)
    match = direct or preceding
    return re.split(_AUTHOR_SEPARATOR, match[1]) if match else []


def _dated_comparison(question):
    """Read two adjacent attributed citations without guessing which work 'original' means."""
    citations = list(_PAIR_REFERENCE.finditer(question))
    if len(citations) != 2:
        return None
    first, second = citations
    connector = question[first.end():second.start()]
    if not re.fullmatch(r"\s*,?\s*(?:with|and|against|versus|vs\.?|с|со|и)\s+"
                        r"(?:(?:the|a|its|a subsequent|её|ее|его|их)\s+)?", connector, re.I):
        return None
    specs = {}
    for match in citations:
        year = match["before"] or match["after"]
        if not year or (match["before"] and match["after"] and match["before"] != match["after"]):
            return None
        role = "replication" if _REPLICATION.fullmatch(match["kind"]) else "original"
        if role in specs:
            return None
        specs[role] = dict(role=role, authors=re.split(_AUTHOR_SEPARATOR, match["authors"]),
                           year=int(year), identifier=None, query="", title=False)
        if role == "replication" and match["type"]:
            specs[role]["requested_type"] = ("direct" if match["type"].casefold().startswith(("direct", "прям"))
                                             else "conceptual")
    return specs


def replication_plan(question, query_en=None):
    replica = _REPLICATION.search(question)
    original = _ORIGINAL.search(question)
    if not replica:
        return None
    if re.search(r"\b(?:DNA|RNA|ДНК|РНК|genome|viral|database|геном\w*|вирусн\w*)\s+replication\b|"
                 r"\breplication of (?:the )?(?:DNA|RNA|genomes?|viruses|databases?|servers?|files?)\b|"
                 r"\bрепликаци\w*\s+(?:ДНК|РНК|геном\w*|баз\w*)\b", question, re.I):
        return None
    if re.search(r"\b(?:original (?:research|data|experiments|studies)|replications|исходн\w* данн\w*)\b", question, re.I):
        return None
    ru = bool(re.search("[а-яё]", question, re.I))
    prompt = ("Уточните название, автора или DOI каждой из двух работ и укажите, где оригинал и где репликация."
              if ru else "Which original study and replication should I check? Give the title, author or DOI of each.")
    pair = {"language": "ru" if ru else "en", "clarification": None,
            "search_terms": " ".join((query_en or "").split())}
    if original is None:
        dated = _dated_comparison(question) if not references_in(question)[0] else None
        if dated:
            pair.update(dated)
            return pair
        # In “a direct replication of X”, X is the original. Its authors
        # must not be sent to Crossref as the authors of the replication.
        clause = question[replica.end():]
        reference = re.match(r"\s*(?:of\s+(?:the\s+)?(?:(?:study|paper|experiment)(?:\s+by)?\s+)?"
                             r"|(?:работы|статьи|исследования|эксперимента)\s+)", clause, re.I)
        if not reference:
            return None
        label = clause[reference.end():]
        ids, clean = references_in(label)
        authors = _authors(clean, "")
        title = re.search(r'[«“"]([^»”"]{4,160})[»”"]', clean)
        year = re.search(r"\b(?:19|20)\d{2}\b", clean)
        doi = ids[0][1] if len(ids) == 1 and ids[0][0] == "doi" else None
        if not (doi or authors or title) or (ids and not doi):
            pair["clarification"] = prompt
        pair["original"] = dict(role="original", authors=authors, identifier=doi,
                                year=int(year[0]) if year else None, title=bool(title),
                                query=title[1] if title else "")
        pair["replication"] = dict(role="replication", authors=[], identifier=None,
                                   year=None, title=False, query="")
        pair["original_first"] = True
        pair["direct_requested"] = bool(re.search(r"\b(?:direct|прям\w*)\s+(?:replication|репликаци\w*)", question, re.I))
        return pair
    markers = sorted([(original, "original"), (replica, "replication")], key=lambda item: item[0].start())
    for i, (marker, role) in enumerate(markers):
        end = markers[i+1][0].start() if i+1 < len(markers) else len(question)
        clause = question[marker.end():end]
        ids, clean = references_in(clause)
        authors = _authors(clean, question[:marker.start()])
        title = re.search(r'[«“"]([^»”"]{4,160})[»”"]', clean)
        dated = clean[:title.start()] + clean[title.end():] if title else clean
        year = re.search(r"\b(?:19|20)\d{2}\b", dated)
        key = ids[0][1] if len(ids) == 1 and ids[0][0] == "doi" else None
        if (ids and not key) or not (key or authors or title):
            pair["clarification"] = prompt
        pair[role] = {"role": role, "authors": authors, "year": int(year[0]) if year else None,
                      "identifier": key, "query": title[1] if title else "", "title": bool(title)}
    if len(_REPLICATION.findall(question)) > 1 or (pair["original"]["identifier"] and
            pair["original"]["identifier"] == pair["replication"]["identifier"]):
        pair["clarification"] = prompt
    return pair


def _rows(spec, hints=()):
    if spec["identifier"]:
        url = sources.BASE["crossref"] + "/" + quote(spec["identifier"], safe="/")
        singleton = True
    else:
        params = {"rows": 12, "filter": "type:journal-article"}
        # Query.author keeps terms scoped to author fields, especially for a replication.
        if spec["authors"]:
            params["query.author"] = " ".join(romanized(name) for name in spec["authors"])
        if spec["query"]:
            params["query.title"] = spec["query"]
        elif spec["role"] == "replication":
            params["query.title"] = "replication"
        if hints:
            params["query.bibliographic"] = " ".join(hints)
        if spec["year"]:
            year = spec["year"]
            params["filter"] += f",from-pub-date:{year}-01-01,until-pub-date:{year}-12-31"
        url = sources.BASE["crossref"] + "?" + urlencode(params)
        singleton = False
    raw = sources.fetch_json("crossref", url)
    if not raw:
        return []
    try:
        items = [raw["message"]] if singleton else raw["message"]["items"]
        result = []
        for item in items:
            card = sources._crossref(item)
            if not card or (spec["identifier"] and card["doi"] != spec["identifier"]):
                continue
            if item.get("subtitle"):
                card["title"] += ": " + sources._text(item["subtitle"][0], 300)
            card["_families"] = [p["family"] for p in (item.get("author") or []) if isinstance(p.get("family"), str)]
            card["_references"] = {doi for ref in item.get("reference", [])
                                   if (doi := sources._doi(ref.get("DOI")))}
            result.append(card)
        return result
    except (KeyError, TypeError, AttributeError, ValueError, IndexError):
        raise sources.SourceError("crossref", "invalid_response") from None


def _matches(spec, row):
    if row.get("kind") not in ("publication", "preprint") or row.get("identity_conflict"):
        return False
    if spec["identifier"]:
        return spec["identifier"] == row.get("doi")
    if spec["year"] and spec["year"] != row.get("year"):
        return False
    families = row.get("_families") or [name.split()[-1] for name in row.get("authors", []) if name.split()]
    if not all(any(_same_name(name, family) for family in families) for name in spec["authors"]):
        return False
    title = row.get("title", "").casefold()
    if spec["title"] and spec["query"].casefold() not in title:
        return False
    if spec["role"] != "replication":
        return True
    requested = spec.get("requested_type")
    if requested:
        types = {m[1] for m in re.finditer(r"\b(direct|conceptual)\s+replication\b", title)}
        if types and requested not in types:
            return False
    return bool(_REPLICATION.search(title))


def _title_reference(row):
    title = re.sub(r"['’]s\s*\(", " (", row["title"])
    return re.search(rf"(?i:\breplication(?: and extension)?\s+of\s+)({_AUTHOR_LIST})\s*\(((?:19|20)\d{{2}})\)", title)


def _linked(original, replica):
    for left, right, relation in ((original, replica, "isreplicatedby"), (replica, original, "isreplicationof")):
        if any(re.sub(r"[-_ ]", "", str(r.get("type", ""))).lower() == relation
               and parse_id(r.get("id")) == ("doi", right["doi"]) for r in left.get("relations", [])):
            return "publisher_relation"
    named = _title_reference(replica)
    if not named or int(named[2]) != original.get("year"):
        return None
    families = original.get("_families") or [name.split()[-1] for name in original["authors"] if name.split()]
    names = re.split(_AUTHOR_SEPARATOR, named[1])
    cited = original["doi"] in replica.get("_references", set()) or any(
        r.get("type") == "references" and parse_id(r.get("id")) == ("doi", original["doi"])
        for r in replica.get("relations", []))
    if cited and all(any(_same_name(name, family) for family in families) for name in names):
        return "replication_title_and_cited_doi"
    return None


def paired_report(report, pair, *, limit, dry_run, library, invoke, coverage):
    en = pair["language"] == "en"
    roles = ("original", "replication") if pair.get("original_first") else ("replication", "original")
    report.update(plan=dict(pair, providers=["crossref"], search_query=report["question"], dry_run=dry_run),
                  answer_scope="study_pair", study_pair={})
    def tr(ru, eng):
        return eng if en else ru
    if pair["clarification"]:
        report.update(status="needs_clarification", clarification=pair["clarification"])
        return report
    if limit < 2:
        report.update(status="needs_clarification", clarification=tr("Для двух записей укажите limit не меньше 2.",
                                                                    "Use a limit of at least two for a pair of records."))
        return report
    offline = report["profile"] == "offline"
    if dry_run or offline:
        for role in roles:
            coverage(report, "crossref", role, "not_called", reason="dry_run" if dry_run else "offline")
    if dry_run:
        report["status"] = "ok"
        return report
    saved = []
    if offline:
        try:
            saved, stamp, truncated = shelf.read(library)
        except (OSError, sqlite3.Error, ValueError):
            coverage(report, "local_library", "search", "source_error", reason="library_unreadable")
            report["status"] = "source_error"
            return report
        report["snapshot_at"] = stamp
        coverage(report, "local_library", "search", "ok" if saved else "empty", count=len(saved))
        if truncated:
            report["gaps"].append(tr("Поиск ограничен последними записями библиотеки.",
                                     "The search covered the most recent library records."))
    deadline = run_deadline()
    matches = {}
    for role in roles:
        spec = dict(pair[role])
        hints = [pair["search_terms"]] if pair.get("search_terms") else []
        if role == "replication" and pair.get("original_first"):
            originals = matches["original"]
            if not originals:
                matches[role] = []
                continue
            if len(originals) == 1:
                study = originals[0]
                authors = [a.split()[-1] for a in study.get("authors", [])[:2] if a.split()]
                hints.extend([*authors, str(study.get("year") or ""), study.get("title", "")])
            else:
                hints.extend([*pair["original"]["authors"], pair["original"]["query"]])
        if role == "original" and len(matches.get("replication", [])) == 1:
            ref = _title_reference(matches["replication"][0])
            if ref:
                hints.extend([ref[1], ref[2]])
                if not spec["identifier"]:
                    # Use the authors' spelling when it matches every surname supplied in the question.
                    cited = re.split(_AUTHOR_SEPARATOR, ref[1])
                    if spec["authors"] and all(any(_same_name(a, b) for b in cited) for a in spec["authors"]):
                        spec["authors"] = cited
                        if not spec["year"]:
                            spec["year"] = int(ref[2])
        rows = saved if offline else invoke(report, "crossref", role, lambda: _rows(spec, hints), deadline)
        matches[role] = [row for row in rows if _matches(spec, row)]
        if role == "replication" and pair.get("direct_requested"):
            matches[role] = [row for row in matches[role] if re.search(r"\bdirect replication\b", row["title"], re.I)]
        if role == "replication" and not spec["identifier"] and pair["original"]["authors"]:
            named = []
            for candidate in matches[role]:
                ref = _title_reference(candidate)
                if ref and all(any(_same_name(name, word) for word in re.split(_AUTHOR_SEPARATOR, ref[1]))
                               for name in pair["original"]["authors"]):
                    named.append(candidate)
            if named:
                matches[role] = named

    # A very common name in a large local shelf is not enough to choose a study.
    bounded = all(len(rows) <= 20 for rows in matches.values())
    linked = [(original, replica, how) for original in (matches["original"] if bounded else []) for replica in matches["replication"]
              if original["doi"] != replica["doi"] and (how := _linked(original, replica))]
    if len(linked) == 1:
        original, replica, how = linked[0]
        matches = {"original": [original], "replication": [replica]}
        report["study_pair"]["relationship"] = how
        if how == "replication_title_and_cited_doi":
            link = {"type": "references", "id": original["doi"], "source": replica["source_url"]}
            if link not in replica["relations"]:
                replica["relations"].append(link)
    if pair.get("original_first") and len(linked) > 1:
        matches["replication"] = [replica for _, replica, _ in linked]
    ambiguous = False
    retained = []
    for role in ("original", "replication"):
        by_doi = {row["doi"]: row for row in matches[role] if row.get("doi")}
        if role == "replication" and pair.get("original_first") and not linked:
            # With no replication author or ID, a lone search hit cannot establish its role.
            continue
        if len(by_doi) == 1:
            row = next(iter(by_doi.values()))
            retained.append((row, 1))
            report["study_pair"][role] = "doi:" + row["doi"]
        elif len(by_doi) > 1:
            ambiguous = True
            if role == "replication" and pair.get("original_first") and linked:
                retained.extend((row, rank) for rank, row in enumerate(list(by_doi.values())[:limit-1], 1))
    report["records"] = reconcile(retained)
    if library and not offline and retained:
        try:
            shelf.save(library, [r for r, _ in retained], report["checked_at"])
        except (OSError, sqlite3.Error, ValueError):
            report["gaps"].append(tr("Не удалось обновить локальную библиотеку.", "Could not update the local library."))
    if ambiguous:
        report.update(status="needs_clarification", clarification=tr(
            "Нашлось несколько подходящих работ. Уточните название или DOI оригинала и репликации.",
            "Several papers fit. Please give the titles or DOIs of the original and replication."))
    elif not retained:
        attempted = [row for row in report["coverage"] if row["called"]]
        if not attempted:
            report["status"] = "not_called"
        elif all(row["status"] == "source_error" for row in attempted):
            report["status"] = "source_error"
        elif any(row["status"] == "source_error" for row in attempted):
            report["status"] = "partial"
        else:
            report["status"] = "empty"
        report["gaps"].append(tr("В полученных записях точного совпадения нет.", "No matching study in the retrieved records."))
    else:
        linked_pair = bool(report["study_pair"].get("relationship"))
        report["status"] = "ok" if report["operation"] == "search" and linked_pair else "partial"
        replication_timed_out = any(row["operation"] == "replication" and row["reason"] == "time_budget_exhausted"
                                    for row in report["coverage"])
        if not linked_pair and pair.get("original_first") and report["study_pair"].get("original") and not replication_timed_out:
            report["status"] = "needs_clarification"
            report["clarification"] = tr(
                "Оригинал найден. Укажите автора, название или DOI репликации, чтобы проверить именно эту пару.",
                "I found the original. Which replication should I check? An author, title or DOI will identify it.")
        if not linked_pair:
            report["gaps"].append(tr("Связь оригинала и репликации по просмотренным данным не подтверждена.",
                                     "The retrieved metadata did not establish the replication relationship."))
        if report["operation"] == "research":
            report["gaps"].append(tr("Для сравнения результатов нужны подтверждающие фрагменты из каждой работы.",
                                     "A comparison of results requires a supporting passage from each study."))
            if pair["replication"].get("requested_type"):
                report["gaps"].append(tr("Тип репликации требует проверки по методам обеих работ.",
                                         "Check both papers’ methods to establish the type of replication."))
    return report
