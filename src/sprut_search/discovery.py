"""Subject-specific discovery routes and manually opened resources."""
import re

from . import interpret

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
    if not query_en and topic != question:
        public_query = interpret.plan(topic)["search_query"]
    if query_en and not re.search(r"[А-Яа-яЁё]", topic):
        public_query += " " + interpret.plan(topic)["search_query"]
    owner_words = " ".join(m[0] for m in re.finditer(_OWNER, question))
    ignored = {s.casefold() for s in re.findall(r"\w+", name + " " + owner_words)}
    terms = [word for word in re.findall(r"[\w]+(?:-[\w]+)*", public_query)
             if word.casefold() not in ignored and not _SCAFFOLD.fullmatch(word)]
    return name, list(dict.fromkeys(terms))


def framework_pattern(name):
    flags = 0 if re.search(r"[a-z][A-Z]", name) else re.I
    words = map(re.escape, re.split(r"[ -]", name))
    return re.compile(r"(?<!\w)" + r"[\s\-‐‑–]+".join(words) + r"(?!\w)", flags)


def matches_framework_topic(terms, text):
    available = {w.casefold().removesuffix("s") for w in re.findall(r"\w+", text)}
    return all(w.casefold().removesuffix("s") in available for term in terms for w in term.split("-"))
