"""Subject-specific discovery routes and manually opened resources."""
import re

from . import interpret
from .question import references_in

EDUCATION = re.compile(r"\b(?:tutor\w*|school\w*|classroom\w*|teacher\w*|pedagog\w*|"
                       r"educati\w*|homework|phonics|literacy|"
                       r"репетитор\w*|школь\w*|учител\w*|педагог\w*|ученик\w*|"
                       r"образовани\w*|обучени\w*\s+(?:дет\w*|чтени\w*|школьник\w*))\b", re.I)

MANUAL = (
    (re.compile(r"\b(?:machine learning|classification|benchmark datasets?|openml|"
                r"машинн\w+ обучени\w*|классификаци\w*|бенчмарк\w*)\b", re.I),
     dict(name="OpenML", url="https://www.openml.org/search?type=data",
          purpose="Наборы данных, версии и задачи машинного обучения")),
    (re.compile(r"\b(?:earthquakes?|seismic\w*|seismolog\w*|землетрясени\w*|сейсм\w*)\b", re.I),
     dict(name="USGS Earthquake Catalog", url="https://earthquake.usgs.gov/earthquakes/search/",
          purpose="Зарегистрированные землетрясения, время, магнитуда и карточки событий")),
)


def suggestions(text=None):
    return [dict(item, mode="manual", called=False) for pattern, item in MANUAL
            if text is None or pattern.search(text)]


_USE = r"\b(?:us(?:e|ed|ing)|employ\w*|evaluat\w*|test(?:ed|ing)?|ran|run(?:ning)?|benchmark\w*|использ\w*|примен\w*|запуск\w*|запуст\w*|тестир\w*|проверял\w*|проверил\w*)\b"
_PAPERS = r"\b(?:papers?|stud(?:y|ies)|articles?|publications?|preprints?|benchmarks?|работ\w*|исследован\w*|стать\w*|публикаци\w*|препринт\w*)\b"
_SOFTWARE = r"\b(?:frameworks?|software|packages?|libraries|library|platforms?|toolkits?|[\w-]*agents?|фреймворк\w*|библиотек\w*|платформ\w*|пакет\w*|агент\w*)\b"
_NAME = r"[A-Za-z][A-Za-z0-9]*(?:[ -][A-Za-z0-9]+){0,8}"
_OWNER = r"(?:[A-Z][A-Za-z0-9-]* +){1,3}(?:Research|Labs|Laboratory|Institute)"
_SCAFFOLD = re.compile(r"(?:" + _USE + "|" + _PAPERS + "|" + _SOFTWARE + r"|primary|authors?|researchers?|experiments?|"
                       r"they|them|their|its|actually|really|conduct(?:ed)?|own|themselves|directly|"
                       r"автор\w*|первичн\w*|сам(?:а|и|о|ом)?|эксперимент\w*|исследовательск\w*|сво(?:и[хм]?|ими|е[йм]|ё[м]|его|й|ю|я)|"
                       r"компани[яиюей]+|помощью|изучени\w*|фактически|задейств\w*|одноим[её]нн\w*|"
                       r"его|е[её]|их|ими|им|ей|укажи(?:те)?|кажд(?:ой|ого|ую)|видно|подтвержда(?:ется|ют)|они)", re.I)
_PRESENTATION = re.compile(r"^(?:(?:укажи|покажи|поясни|приведи)(?:те)?\s+(?:для каждой|где|источник|ссылк)|"
                           r"(?:как|чем|где)\s+(?:это|такое применение|применение)\s+(?:подтвержд|видно|показан)|"
                           r"(?:cite|give|provide|show)\s+(?:(?:an?|the|your|exact)\s+)*(?:source|citation|link|passage)|"
                           r"(?:where|how)\s+(?:is|was)\s+(?:this|its use)\s+(?:shown|documented|confirmed))", re.I)


def framework_query(question, public_query, query_en=None):
    """Return a single named tool and the requested subject words from the public plan."""
    if not (re.search(_USE, question, re.I) and re.search(_PAPERS, question, re.I)):
        return None
    clauses = re.split(r"(?<=[.?!;])\s+", question)
    topic = " ".join([clauses[0], *(c for c in clauses[1:] if not _PRESENTATION.match(c))])
    cleaned = re.sub(_OWNER, " ", topic)
    proposals = re.findall(r'["«“]([^"«“»”]+)["»”]', cleaned)
    labelled = re.search(_SOFTWARE, cleaned, re.I)
    if proposals and not labelled and not any(re.search(r"[a-z][A-Z]", name) for name in proposals):
        return None
    if not proposals:
        for match in re.finditer(r"(?<![\w-])[A-Z][A-Za-z0-9-]*(?: +[A-Z][A-Za-z0-9-]*){0,5}(?![\w-])", cleaned):
            name = match[0]
            distinctive = bool(re.search(r"[a-z][A-Z]|^[A-Z]{2,}[a-z0-9]", name))
            adjacent = re.match(r"\s+" + _SOFTWARE, cleaned[match.end():], re.I) or re.search(
                _SOFTWARE + r"\s+$", cleaned[:match.start()], re.I)
            if distinctive or adjacent or (" " in name and re.search(_SOFTWARE, name, re.I)):
                if not re.fullmatch(_SOFTWARE, name, re.I) or distinctive:
                    proposals.append(name)
    names = list(dict.fromkeys(" ".join(name.split()) for name in proposals))
    if len(names) != 1 or not re.fullmatch(_NAME, names[0]):
        return None
    # Mixed-case measurements (e.g. letter/digit biomarker names) also occur
    # after "used". Without software context, only consider alphabetic names
    # with two substantial mixed-case parts.
    if not labelled and not re.fullmatch(r"[A-Z][a-z]{2,}(?:[A-Z][a-z]{2,}|[A-Z]{3,})+", names[0]):
        return None
    name = names[0]
    owner_words = " ".join(m[0] for m in re.finditer(_OWNER, question))
    ignored = {s.casefold() for s in re.findall(r"\w+", name + " " + owner_words)}

    def subject_terms(text):
        return [word for word in re.findall(r"[\w]+(?:-[\w]+)*", text)
                if word.casefold() not in ignored and not _SCAFFOLD.fullmatch(word)]

    original = subject_terms(interpret.plan(topic)["search_query"] if query_en or topic != question else public_query)
    if not query_en:
        return name, list(dict.fromkeys(original)), None
    # A hint is topic vocabulary, not a bibliography to intersect. A list of
    # separate papers and their titles cannot safely be rewritten into a subject.
    ids, remaining = references_in(query_en)
    work_ids = {value.removeprefix("10.48550/arxiv.") for _, value in ids}
    work_ids.update(re.findall(r"\b(?:arxiv\s*:\s*|https?://arxiv\.org/abs/)"
                               r"(\d{4}\.\d{4,5})(?:v\d+)?\b", remaining, re.I))
    if len(work_ids) > 1:
        return name, original, "multiple_work_ids"

    def compact(text):
        return re.sub(r"[^a-z0-9]", "", text.casefold())

    def remove_named_repo(match):
        if compact(match[2]) == compact(name) and compact(match[1]) == compact(owner_words):
            return " "
        return match[0]

    clean = re.sub(r"(?:https?://github\.com/)?([\w.-]+)/([\w-]+)(?:\.git)?\b", remove_named_repo, query_en, flags=re.I)
    if not original:
        # The generic software-use question supplies no additional subject.
        # Keep words such as "memory" or "wind turbine" supplied by the caller.
        clean = re.sub(r"\bframework\s+(?:as an?\s+)?(?:experimental\s+)?harness\b", "framework", clean, flags=re.I)
        # Only drop a methods-page label beside the index name or "section".
        # "mixed methods" and "numerical methods" are substantive search terms.
        clean = re.sub(r"\barxiv\s+methods(?=\s+(?:evaluat\w*|benchmarks?|experiments?)\b)|"
                       r"\bmethods\s+sections?\b|\barxiv\b", " ", clean, flags=re.I)
    if clean != query_en:
        public_query = interpret.plan(topic, clean)["search_query"]
    terms = subject_terms(public_query)
    if not re.search(r"[А-Яа-яЁё]", topic):
        terms += original
    return name, list(dict.fromkeys(terms)), "normalized_search_hint" if clean != query_en else None


def framework_pattern(name):
    flags = 0 if re.search(r"[a-z][A-Z]", name) else re.I
    words = map(re.escape, re.split(r"[ -]", name))
    return re.compile(r"(?<!\w)" + r"[\s\-‐‑–]+".join(words) + r"(?!\w)", flags)


def matches_framework_topic(terms, text):
    available = {w.casefold().removesuffix("s") for w in re.findall(r"\w+", text)}
    return all(w.casefold().removesuffix("s") in available for term in terms for w in term.split("-"))
