"""Compare a specific assertion with attributable, licensed text of the same work.

The rules recognize a complete statement, an explicit opposite direction, or a
different reported point estimate with the same surrounding statement. Partial
word overlap, a matched number or an LLM's translation cannot decide a verdict.
"""
from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from decimal import Decimal, DecimalException, localcontext

from .quantities import check_quantity
from . import claim_ranges
from .records import parse_id
from .interpret import _terms
from .source_http import SourceError
from .source_jats import _grant


_EXPLANATIONS = {
    "same_statement": "The cited location states the claim with its scope and qualifiers.",
    "opposite_direction": "The cited location reports the opposite direction or explicitly negates that change under the same conditions.",
    "different_scaled_value": "The cited statement gives a different signed value after exact SI unit conversion.",
    "different_range": "The cited measurement reports a different interval after exact conversion of both endpoints.",
    "reported_interval": "The cited Results passage reports this interval under the stated conditions.",
    "different_value": "The cited location reports a different value for the same stated quantity and conditions.",
    "different_uncertainty": "The cited location reports a different uncertainty for the same estimate, unit and conditions.",
    "conflicting_passages": "The inspected locations disagree on this claim. The difference needs interpretation.",
    "identity_unconfirmed": "The supplied record does not identify one unambiguous article DOI.",
    "editorial_status": "An editorial notice or publication status requires review before using this version as evidence.",
    "no_eligible_passage": "No attributable passage with a verified identity, license and locator was available.",
    "locator_unavailable": "The specified locator was absent from the eligible passages of this article.",
    "population_mismatch": "The located statement names a different population or group.",
    "unit_mismatch": "The located measurement uses a different unit. No conversion was assumed.",
    "uncertainty_mismatch": "The located statement uses a different uncertainty convention or includes uncertainty missing from the claim.",
    "no_matching_statement": "The inspected text did not establish the full claim, including its scope, units, uncertainty and direction. A matching topic alone is insufficient.",
}

# Keep SI units, chemical formulas, inequalities, subscripts and case-sensitive
# identifiers distinct. Only the first letter of ordinary sentence-initial
# words is folded. Unit conversions are restricted to unambiguous scalar literals.
_DIGIT = r"[+−-]?(?:\d+(?:[.]\d+)?|[.]\d+)(?:[eE][+−-]?\d+)?"
_ESTIMATE_LEAD = (r"(?:\b(?:was|were)\s+|\b(?:increased|decreased|reduced|raised|lowered)\s+by\s+"
                  r"|\b(?:составил[аои]?|составлял[аои]?)\s+|\s=\s*)")
_MEASURE = re.compile(_ESTIMATE_LEAD + rf"(?P<estimate>{_DIGIT})(?![\d.,]\d)", re.I)
_QUANTITY_START = re.compile(_ESTIMATE_LEAD + r"(?=[+−.\d-])", re.I)
_DIRECTION = re.compile(
    r"\b(?:(did not) (increase|decrease|reduce|raise|lower)|"
    r"(increased|raised|decreased|reduced|lowered|higher|lower)|"
    r"(повысил[аои]?|увеличил[аои]?|понизил[аои]?|снизил[аои]?|выше|ниже))\b", re.I)
_POSITIVE = {"increase", "raise", "increased", "raised", "higher", "выше"}
_HEDGE = re.compile(
    r"\b(?:whether|hypothes\w*|could|might|may|would|expect\w*|probably|perhaps|planned|"
    r"we aimed|our aim|expected to|assuming|if|suggest\w*|we predict\w*|speculat\w*|"
    r"предполож\w*|ожида\w*|возможно|гипотез\w*|если|планировал\w*)\b", re.I)
_INELIGIBLE_SECTION = re.compile(
    r"\b(?:background|introduction|references|acknowledg\w*|bibliography|objectives?|"
    r"hypothesis|limitations|previous studies|введение|литература|гипотез\w*)\b", re.I)
_SENTENCES = re.compile(r"(?<=[.!?])\s+(?=[A-ZА-ЯЁ(])")
_LABELLED_VALUE = re.compile(r"\b([^\W\d_][\w-]{2,})(?:\s+(?:region|group|site|cohort))?\s*"
                             r"\(\s*[+−-]?\d+(?:[.,]\d+)?\s*(?:%|[^\W\d_])", re.I)
_UNCERTAINTY = re.compile(r"±|\d\s*(?:σ|sigma)\b|\b(?:CI|SD|SE|SEM|confidence intervals?|credible intervals?|"
                         r"standard (?:errors?|deviations?)|доверительн\w* интервал\w*)\b")
_RADIUS = re.compile(rf"±\s*(?P<radius>{_DIGIT})(?![\d.,]\d)")
_FIRST_WORD = re.compile(r"^(?:The|An?|In|On|At|From|During|For|With|Compared|Each|Mean|Median|"
                         r"Group|Treatment|Control|Table|Data|Water|Mulch|All|We|В|При|Средн\w+)\b")
_POPULATION = r"(?:adults|children|adolescents|adult participants|group [A-Z0-9]+|the (?:control|treatment) group)"
_UNIT = re.compile(r"\s*(%|°[CF]|K|kg|mg|µg|g|mm|cm|km|m|ms|s|h|minutes?|seconds?|days?|years?|"
                   r"mL|L|MPa|kPa|Pa|mW|MW|W)(?![\w/·^⁻])"
                   r"(?!\s+(?:[*/·^]|per\b|(?:m|s|h|kg|km|mol|ha|Hg|K|Pa)(?:\b|[-⁻])))")


# A different measurement can coexist with an existential observation, a bound,
# or a rough estimate, even when all the other words are identical.
_NONEXCLUSIVE = re.compile(
    r"[<>≤≥]|\b(?:not|never|some|sometimes|one|any|an|several|a few|at least|at most|no more|no less|"
    r"less than|more than|up to|approximately|around|about|roughly|between|another|occasionally|"
    r"не|около|примерно|иногда|один|одна|одно|некоторые)\b|(?:^|, |\b(?:in|for|of|from) )a |"
    r"\b(?:over|under|below|above)\s+(?=[+−.\d-])",
    re.I,
)


def _rounding_may_agree(left: str, right: str) -> bool:
    """Differently rounded reports can describe the same underlying measurement."""
    try:
        fine, coarse = sorted((Decimal(left), Decimal(right)), key=lambda d: d.as_tuple().exponent)
        fine_exp, coarse_exp = fine.as_tuple().exponent, coarse.as_tuple().exponent
        if fine_exp == coarse_exp:
            return fine == coarse
        with localcontext() as ctx:
            ctx.prec = max(len(fine.as_tuple().digits), len(coarse.as_tuple().digits)) + 3
            # Include the boundary: the rounding convention may be unspecified.
            half_step = Decimal((0, (5,), coarse_exp - 1))
            return abs(fine - coarse) <= half_step
    except DecimalException:
        return True  # Outside the arithmetic bounds, defer to manual review.


def _form(value: str) -> str:
    text = unicodedata.normalize("NFC", value.strip()).replace("−", "-")
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"(?<=\d)\s+(?:percent|per cent)\b", "%", text)
    text = re.sub(r"\s*±\s*", " ± ", text)
    text = re.sub(r"(\d)\s+%", r"\1%", text)
    return _FIRST_WORD.sub(lambda m: m[0].lower(), text).strip().removesuffix(".").strip()


def _scope_form(text: str) -> str:
    """Keep the same explicit population when it moved within a simple clause."""
    match = re.fullmatch(rf"in ({_POPULATION}), ([^,;]+)", text)
    if match:
        return _form(match[2]) + " {population} " + match[1]
    match = re.fullmatch(rf"([^,;]+?) in ({_POPULATION})( (?:was|were) .+)?", text)
    if match:
        return _form(match[1] + (match[3] or "")) + " {population} " + match[2]
    return text


def _direction_frame(text: str) -> tuple[str, str, bool] | None:
    hits = list(_DIRECTION.finditer(text))
    if len(hits) != 1:
        return None
    m = hits[0]
    word = (m[2] or m[3] or m[4]).lower()
    direction = "up" if word in _POSITIVE or word.startswith(("повысил", "увеличил")) else "down"
    # Merely failing to increase does not imply a decrease (or vice versa).
    shape = "{comparative}" if word in {"higher", "lower", "выше", "ниже"} and not m[1] else "{change}"
    return text[:m.start()] + shape + text[m.end():], direction, bool(m[1])


def _point_estimate(text: str) -> tuple[str, str] | None:
    matches = list(_MEASURE.finditer(text))
    if len(matches) != 1:
        return None
    start, end = matches[0].span("estimate")
    # The first number of an interval, count range or clock is not an
    # independently reported point estimate.
    if re.match(r"\s*(?:[-–—:/]|to\b|and\b)", text[end:]):
        return None
    return text[:start] + "{value}" + text[end:], text[start:end]


def _scaled_measure(claim: str, statement: str) -> dict | None:
    """Convert a terminal scalar only when its full proposition and population still match."""
    left, _, left_group = claim.partition(" {population} ")
    right, _, right_group = statement.partition(" {population} ")
    if left_group != right_group:
        return None
    ours, theirs = list(_QUANTITY_START.finditer(left)), list(_QUANTITY_START.finditer(right))
    if len(ours) != 1 or len(theirs) != 1 or left[:ours[0].end()] != right[:theirs[0].end()]:
        return None
    result = check_quantity(right[theirs[0].end():], left[ours[0].end():])
    return result if result["status"] == "ok" else None


def _compare(claim: str, statement: str) -> str | None:
    claim, statement = _scope_form(claim), _scope_form(statement)
    if claim == statement:
        return "same_statement"
    if not _NONEXCLUSIVE.search(claim):
        reason = claim_ranges.same_frame(claim, statement)
        if reason:
            return reason
    ours, theirs = _direction_frame(claim), _direction_frame(statement)
    if ours and theirs and ours[0] == theirs[0]:
        if ours[1:] == theirs[1:]:
            return "same_statement"
        uncertain_scope = re.search(r"\b(?:not|no|never|neither|failed|absence|non.?significant|"
                                    r"не|никогда)\b|[<>≤≥]", ours[0], re.I)
        if (not uncertain_scope and not _NONEXCLUSIVE.search(ours[0])
                and (ours[1] == theirs[1] or not (ours[2] or theirs[2]))):
            return "opposite_direction"
    scaled = _scaled_measure(claim, statement)
    if scaled and scaled["draft"]["unit"] != scaled["reported"]["unit"]:
        if scaled["comparison"] == "equivalent":
            draft = scaled["draft"]["value"]
            # A unit conversion alone cannot justify extra explicit precision in prose.
            if "." in draft or "," in draft:
                draft_digits = Decimal(scaled["draft"]["base_value"]).as_tuple().digits
                original_digits = Decimal(scaled["reported"]["base_value"]).as_tuple().digits
                if len(draft_digits) > len(original_digits):
                    return None
            return "same_statement"
        if (scaled["comparison"] == "different_value" and not _NONEXCLUSIVE.search(claim)
                and not _rounding_may_agree(scaled["draft"]["base_value"], scaled["reported"]["base_value"])):
            return "different_scaled_value"
    left, right = _point_estimate(claim), _point_estimate(statement)
    if left and right and left[0] == right[0] and left[1] != right[1]:
        # Decimal precision alone cannot establish a contradiction.
        if not _NONEXCLUSIVE.search(claim) and not _rounding_may_agree(left[1], right[1]):
            return "different_value"
    if left and right and left[1] == right[1]:
        lrad, rrad = list(_RADIUS.finditer(claim)), list(_RADIUS.finditer(statement))
        if len(lrad) == len(rrad) == 1:
            l, r = lrad[0], rrad[0]
            if (claim[:l.start()] == statement[:r.start()] and claim[l.end():] == statement[r.end():]
                    and not _NONEXCLUSIVE.search(claim)
                    and not _rounding_may_agree(l["radius"], r["radius"])):
                return "different_uncertainty"
    return None


def _eligible(record: dict, passage: dict) -> bool:
    if not all(isinstance(passage.get(key), str) and passage[key].strip()
               for key in ("text", "locator", "url", "license", "license_url", "attribution")):
        return False
    doi = parse_id(record.get("doi"))
    if passage.get("doi") and parse_id(passage["doi"]) != doi:
        return False
    pmcid = parse_id(passage.get("pmcid"))
    if passage.get("pmcid") and (not pmcid or pmcid[0] != "pmcid" or pmcid != parse_id(record.get("pmcid"))):
        return False
    if not passage.get("doi") and not pmcid:
        return False
    try:
        label, _ = _grant(passage["license_url"])
    except SourceError:
        return False
    return label == passage["license"]


def _statement_candidate(text: str) -> bool:
    if (_HEDGE.search(text) or "?" in text or "[ref" in text or
            text.endswith(("…", "...")) or any(char in text for char in ('"', "«", "»", "“", "”"))):
        return False
    return len(re.findall(r"[^\W\d_]+", text)) >= 3


def _table_match(claim: str, passage: dict) -> str | None:
    table = passage.get("table", {})
    # The caption retains the time point and other conditions. The row and
    # column distinguish groups, outcomes, units and uncertainty conventions.
    fields = ("caption", "row", "column", "value")
    if not all(isinstance(table.get(k), str) and table[k].strip() for k in fields):
        return None
    parts = claim.split("|")
    if len(parts) == 5:
        if not table.get("note") or _form(parts[4]) != _form(table["note"]):
            return None
        parts.pop()
    if len(parts) != len(fields):
        return None
    if any(_form(part) != _form(table[key]) for key, part in zip(fields[:3], parts[:3])):
        return None
    value, observed = _form(parts[3]), _form(table["value"])
    if value == observed:
        return "same_statement"
    # A discrepancy between explicitly labelled numeric values is meaningful
    # only if the rest, including signs, units and uncertainty, still matches.
    return _compare("value was " + value, "value was " + observed)


def _statements(text: str) -> list[str]:
    sentences = _SENTENCES.split(text)
    # Numbered assertions (e.g. 'F1. (meta)data ...') may look like two
    # sentences. Always consider a full eligible paragraph before its parts.
    return [text, *sentences] if len(sentences) > 1 else [text]


def _reported_range(claim, passage):
    """Verify a measurement in a complete quoted Results passage, including all its qualifications."""
    if (passage.get("requires_context_review") or passage.get("kind") == "table_cell" or
            passage.get("section", "").casefold() not in {"results", "findings"}):
        return None
    # Compare the printed labels of internal figure/table links. Bibliographic
    # references, including numeric citations, still require manual interpretation.
    label = r"\[ref: ((?:Fig\.?|Figure|Table) [0-9]+[a-z]?)\]"
    source = re.sub(label, r"\1", passage["text"])
    if "[ref" in source:
        return None
    proposed = list(claim_ranges.intervals(re.sub(label, r"\1", claim)))
    observed = list(claim_ranges.intervals(_form(source)))
    if len(proposed) != 1 or len(observed) != 1 or proposed[0][0] != observed[0][0]:
        return None
    sentence = next((s for s in _SENTENCES.split(source) if list(claim_ranges.intervals(s))), "")
    if (not _statement_candidate(sentence) or _NONEXCLUSIVE.search(sentence) or
            not re.search(r"\b(?:ranged|range|we (?:estimate[d]?|measured|observed|found|report(?:ed)?))\b",
                          sentence, re.I)):
        return None
    reason = claim_ranges.compare_bounds(observed[0][1], proposed[0][1])
    if reason == "different_range" and not claim_ranges.explicit_bounds(observed[0][0]):
        return None
    if reason:
        return ("reported_interval" if reason == "same_statement" else reason, passage,
                {"statement": sentence, "reported_interval": list(observed[0][1]),
                 "unit": observed[0][1][-1]["unit"], "scope": "reported_interval"})
    return None


def _reason(claim: str, passage: dict) -> set[str]:
    if passage.get("kind") == "table_cell":
        match = _table_match(claim, passage)
        return {match} if match else set()
    text = passage["text"]
    if (passage.get("requires_context_review") or _INELIGIBLE_SECTION.search(passage.get("section") or "")
            or not _statement_candidate(text)):
        return set()
    sentences = _SENTENCES.split(text)
    # Do not cut a qualifying/reversing follow-up out of the quoted paragraph.
    if len(sentences) > 1 and re.search(r"\b(?:however|but|except|only|incorrect|contrary|"
                                       r"overstat\w*|mislead\w*|did not hold|was false|"
                                       r"not (?:the case|supported|observed|confirmed|reproduc\w*)|"
                                       r"однако|но|только|кроме|ошибоч\w*)\b", text, re.I):
        return set()
    return {match for sentence in _statements(text) if (match := _compare(claim, _form(sentence)))}


def _quantity_context(claim: str, passage: dict) -> dict:
    table = passage.get("table") if passage.get("kind") == "table_cell" else None
    if table:
        # A column header such as 'mean (kg), SD' is preserved verbatim. Its
        # notation must travel with the cell, even if no unit can be parsed.
        return {k: table[k] for k in ("row_headers", "row", "column", "value", "caption", "note") if k in table}
    statement = next(s for s in _statements(passage["text"]) if _compare(claim, _form(s)))
    text = _form(statement)
    bounds = list(claim_ranges.intervals(text))
    if len(bounds) == 1:
        return {"statement": statement, "reported_interval": list(bounds[0][1]),
                "unit": bounds[0][1][-1]["unit"]}
    estimates = list(_MEASURE.finditer(text))
    estimate = estimates[0] if len(estimates) == 1 else None
    unit = radius = None
    if estimate:
        after = text[estimate.end("estimate"):]
        radius = _RADIUS.match(after.lstrip())
        unit = _UNIT.match(after.lstrip()[radius.end():] if radius else after)
    population = re.search(rf"\b[Ii]n ({_POPULATION})\b", statement)
    scaled = _scaled_measure(_scope_form(claim), _scope_form(text))
    context = {"statement": statement, "point_estimate": estimate["estimate"] if estimate else None,
               "unit": unit[1] if unit else None, "population_or_group": population[1] if population else None,
               "plus_minus": radius["radius"] if radius else None,
               "uncertainty_explicit": bool(_UNCERTAINTY.search(statement))}
    if scaled:
        context.update(point_estimate=scaled["reported"]["value"], unit=scaled["reported"]["unit"],
                       unit_comparison=scaled)
    return context


def _context_mismatch(claim: str, statement: str) -> str | None:
    """Explain close misses without using a different population or unit as proof."""
    claim, statement = _scope_form(claim), _scope_form(statement)
    if claim == statement:
        return None
    left, sep, left_group = claim.partition(" {population} ")
    right, _, right_group = statement.partition(" {population} ")
    if left == right and left_group != right_group and (sep or right_group):
        return "population_mismatch"
    scaled = _scaled_measure(claim, statement)
    if scaled and scaled["comparison"] == "different_dimension":
        return "unit_mismatch"
    # Mask just one unambiguous feature at a time. Never use topic overlap
    # to label an unrelated paragraph as a near miss.
    if (re.sub(r"\b(?:SEM|SD|SE|CI)\b", "{uncertainty}", claim) ==
            re.sub(r"\b(?:SEM|SD|SE|CI)\b", "{uncertainty}", statement)):
        return "uncertainty_mismatch"

    def unit_frame(s: str) -> str:
        estimates = list(_MEASURE.finditer(s))
        if len(estimates) != 1:
            return s
        start = estimates[0].end()
        radius = re.match(rf"\s*±\s*{_DIGIT}", s[start:])
        if radius:
            start += radius.end()
        m = _UNIT.match(s[start:])
        return s[:start] + "{unit}" + s[start+m.end():] if m else s
    if unit_frame(claim) == unit_frame(statement):
        return "unit_mismatch"
    # An estimate can be omitted from a paraphrase, but this checker cannot
    # silently discard the author's explicitly stated uncertainty.
    if _RADIUS.sub("", claim).split() == _RADIUS.sub("", statement).split():
        return "uncertainty_mismatch"
    return None


def _result(reason: str, evidence: list[dict] | None = None) -> dict:
    verdict = {"same_statement": "supports", "reported_interval": "supports", "opposite_direction": "contradicts",
               "different_value": "contradicts", "different_scaled_value": "contradicts",
               "different_range": "contradicts",
               "different_uncertainty": "contradicts"}.get(reason, "insufficient")
    return {"verdict": verdict, "reason": reason, "explanation": _EXPLANATIONS[reason],
            "evidence": evidence or []}


def _reading_bounds(bounds):
    """Identify candidate reading locations even when a draft swapped the unit on both bounds."""
    signatures = set()
    for field in ("value", "base_value"):
        values = [Decimal(x[field].replace("−", "-").replace(",", ".")) for x in bounds]
        signatures.add((field, bounds[0]["base_unit"], *values))
    return signatures


def review_passages(terms, record, passages, *, locator=None, nearby=(), related=None, claim=""):
    """Return attributable reading leads. A vocabulary match never warrants a verdict."""
    generic = {"result", "mean", "value", "group", "report", "show", "chang", "higher", "during",
               "lower", "effect", "increase", "decrease", "found", "measur", "compar"}
    query = {t for t in terms if len(t) > 2 and t not in generic and not t.isdigit()}
    asks_for_number = any(re.match(r"[+−-]?\d", t) for t in terms)
    metric_codes = {t for t in query if re.fullmatch(r"[^\W\d_]+\d+(?:\.\d+)?", t)}
    preferred = {item["locator"] for item in nearby}
    requested = list(claim_ranges.intervals(claim))
    years = set(re.findall(r"\b(?:18|19|20)\d\d\b", claim))
    topics, bounds = set(), set()
    if len(requested) == 1:
        frame, interval = requested[0]
        topics = _terms(frame.replace("{range}", "")) & query
        bounds = _reading_bounds(interval)
    choices = []
    for p in passages:
        if not _eligible(record, p) or (locator and locator != p["locator"]):
            continue
        explicit = p["locator"] == locator or p["locator"] in preferred
        if not explicit and (_INELIGIBLE_SECTION.search(p.get("section") or "") or p.get("kind") == "table_cell"):
            continue
        # JATS renders a numeric index explicitly (e.g. PM_(2.5)). Include its
        # common plain-text spelling for passage retrieval only.
        label_text = re.sub(r"(?<=[^\W\d_])_\((\d+(?:\.\d+)?)\)", r"\1", p["text"])
        words = _terms(p["text"])
        if label_text != p["text"]:
            words |= _terms(label_text)
        overlap = query & words
        # Broader research questions can have related measured quantities. They only
        # rank places to inspect and are never used by the proposition verifier.
        overlap.update(term for term, alternatives in (related or {}).items()
                       if term in query and alternatives & words)
        surrounding = " ".join(x["text"] for x in p.get("context", []) if isinstance(x, dict) and x.get("text"))
        context_overlap = query & _terms(surrounding) if surrounding and len(overlap) >= 2 else set()
        matched_intervals = []
        if topics & words and years <= words:
            matched_intervals = [pair for _, pair in claim_ranges.intervals(p["text"])
                                 if bounds & _reading_bounds(pair)]
        if not explicit and not matched_intervals and (len(overlap) < 2 or 2 * len(overlap | context_overlap) < len(query)):
            continue
        numeric_result = bool(re.search(r"\d", p["text"]) and
                              re.search(r"\b(?:higher|lower|increased|decreased|reduced|greater|less|was|were)\b",
                                        p["text"], re.I))
        # A list such as “Northern (58.2 ...), Central (46.6 ...)” is more
        # useful for checking a group than a general discussion naming it.
        labelled = asks_for_number and metric_codes <= words and any(
            _terms(label) & overlap for label in _LABELLED_VALUE.findall(label_text))
        lead = p
        if len(matched_intervals) == 1:
            reported = matched_intervals[0]
            draft = requested[0][1]
            equal = all(Decimal(a["base_value"]) == Decimal(b["base_value"]) for a, b in zip(reported, draft))
            lead = dict(p, quantity_comparison={
                "scope": "quantity_only", "comparison": "equivalent" if equal else "different_value",
                "reported": dict(zip(("lower", "upper"), reported)), "draft": dict(zip(("lower", "upper"), draft)),
            })
        choices.append((not explicit, not matched_intervals, -(len(overlap) + 2 * labelled), not labelled,
                        not numeric_result, len(p["text"]), p["locator"], lead))
    selected = []
    for *_, passage in sorted(choices, key=lambda entry: entry[:-1]):
        if any(passage["text"] in item["text"] or item["text"] in passage["text"] for item in selected):
            continue
        selected.append(dict(passage, record_id=record.get("record_id"), doi=record.get("doi"),
                             read_scope=passage.get("read_scope", "fulltext_passage")))
        if len(selected) == 2:
            break
    return selected


def assess(claim: str, record: dict, passages: Iterable[dict], *, locator: str | None = None) -> dict:
    """Compare the claim against this work only, using the source's language."""
    doi = parse_id(record.get("doi")) if record else None
    if not doi or doi[0] != "doi" or record.get("identity_conflict"):
        return _result("identity_unconfirmed")
    if record.get("integrity", "unknown") != "unknown" or record.get("kind") in {
            "retraction", "correction", "dataset", "software"}:
        return _result("editorial_status")
    eligible = [p for p in passages if _eligible(record, p)]
    if not eligible:
        return _result("no_eligible_passage")
    if locator is not None and not any(p["locator"] == locator for p in eligible):
        return _result("locator_unavailable")
    normalized = _form(claim)
    matches = []
    if _statement_candidate(normalized):
        matches = [(reason, p, None) for p in eligible for reason in sorted(_reason(normalized, p))]
    if list(claim_ranges.intervals(normalized)):
        matches.extend(item for p in eligible if (item := _reported_range(normalized, p)))
    if not matches and not _statement_candidate(normalized):
        return _result("no_matching_statement")
    agreements = {"same_statement", "reported_interval"}
    supporting = next((p for r, p, _ in matches if r in agreements), None)
    opposing = next((p for r, p, _ in matches if r not in agreements), None)
    if supporting is not None and opposing is not None:
        return _result("conflicting_passages", [supporting, opposing])
    for reason, p, context in matches:
        if locator is None or locator == p["locator"]:
            result = _result(reason, [p])
            if p.get("kind") == "table_cell":
                result["scope"] = "reported_table_cell"
            if p.get("kind") == "table_cell" or re.search(r"\d", normalized):
                result["quantitative_context"] = context or _quantity_context(normalized, p)
            return result
    for p in eligible:
        if (locator and locator != p["locator"] or p.get("kind") == "table_cell" or
                _INELIGIBLE_SECTION.search(p.get("section") or "") or not _statement_candidate(p["text"])):
            continue
        for statement in _statements(p["text"]):
            reason = _context_mismatch(normalized, _form(statement))
            if reason:
                result = _result(reason)
                result["nearby_locations"] = [{k: p[k] for k in ("locator", "url")}]
                result["review_passages"] = review_passages(_terms(claim), record, eligible, locator=locator, claim=claim,
                                                           nearby=result["nearby_locations"])
                return result
    result = _result("no_matching_statement")
    result["review_passages"] = review_passages(_terms(claim), record, eligible, locator=locator, claim=claim)
    return result
