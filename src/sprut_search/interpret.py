"""Small deterministic query planner and passage selector. No model or network calls."""
from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from . import research_terms


# Only search scaffolding is removed. Unknown subject words survive in the query.
_STOP = set("""
a an the and or of with in on for to as at from into by its how what which is are do does
have has had was were be been being did will would could can may might you we i me us my your there this that these those them their it
find give show tell search research paper papers publication publications studies study scientific
please about regarding related concerning recent latest available published literature
articles article list review reviews systematic evidence according get need looking known know
where stated say says some any between most such under using use used much many question
references overview sources links examine investigate whether provide summarize
по о об обо про с со в во для из от и или у на к за мне меня я ты вы мы это этом эти этой
эту этот что как какие какая какой каких где есть ли бы был была было были будут можно нужно нужен нужна нужны найти
найди поищи ищу дай покажи расскажи подбери пожалуйста поиск работы работ работах статей
статьи статью статьях статьям публикации публикаций публикациях научные научных научная наука
исследования исследований исследованиях исследование исследовать исследуй литература литературу
данный тему теме известны известно известного последние свежие обзор обзоры обзоров доступные
между ими них же какие-либо либо нибудь разница что-нибудь сколько насколько именно опубликованные
открытые открытых доступные доступных мне понять том них информацию источники ссылками ссылки
сможешь хотелось нужны объясни подобрать привести сделай подготовь приведи сравни между ли
над под при среди когда показали показывают показало выяснили установили изучали именно
идёт речь меняют меняется изменяют меняет действительно непосредственно
который которую которая которые которых испытывает испытывают испытываемую
""".split())

# These small retrieval glosses are deliberately not a general translation service.
# Retaining unknown words is important for organisms, materials, places and interventions.
_GLOSSES = (
    (r"\bвзаимн\w*\s+обучени\w*\b", "peer tutoring"),
    (r"\b(?:школьни[кц]\w*|школ(?:а|е|ах|ы)?)\b", "school"),

    (r"\bгородск\w*\s+остров\w*\s+тепла\b", "urban heat island"),
    (r"\bостров\w*\s+тепла\b", "heat island"),
    (r"\b(?:набор\w*\s+данных|датасет\w*)\b", "dataset"),
    (r"\b(?:программн\w*\s+обеспечени\w*|исходн\w*\s+код\w*)\b", "software"),
    (r"\bмашинн\w*\s+обучени\w*\b", "machine learning"),
    (r"\bизменени\w*\s+климат\w*\b", "climate change"),
    (r"\bкачеств\w*\s+сна\b", "sleep quality"),
    (r"\bсолнечн\w*\s+(?:панел\w*|элемент\w*|батаре\w*)\b", "solar cells"),
    (r"\bсолнечн\w*\s+энерги\w*\b", "solar energy"),
    (r"\b(?:принцип\w*|требовани\w*)\b", "principles"),
    (r"\bтемператур\w*\b", "temperature"), (r"\bмарокко\b", "Morocco"),
    (r"\bкофеин\w*\b", "caffeine"), (r"\b(?:сон|сна|сне|сном)\b", "sleep"),
    (r"\bпер[оа]вскит\w*\b", "perovskite"), (r"\bустойчивост\w*\b", "stability"),
    (r"\bмикропластик\w*\b", "microplastics"), (r"\b(?:океан\w*)\b", "ocean"),
    (r"\bзелен\w*\s+насаждени\w*\b", "green space"),
    (r"\b(?:взрослы\w*|взрослого)\b", "adults"), (r"\b(?:детей|детям|дети)\b", "children"),
    (r"\bподростк\w*\b", "adolescents"),
    (r"\bвлия\w*\b", "effect"), (r"\bсвязан\w*\b", "association"),
    (r"\bэффект\w*\b", "effect"), (r"\bсравн\w*\b", "comparison"),
)
_RELATION = set("""
effects effect impact impacts affect affects influence influences relationship association
associations associated compare compares comparison versus vs explain means mean meaning
definition evidence literature methods method results result response role dataset datasets
increase increases decrease decreases improve improves reduce reduces change changes
software data found reported showed help helps alter alters measure measured
evaluate assess affecting changing demonstrate directly
код софт означают означает работает работают разница отношении меняет меняют
меняется изменяет изменяют изменяется может могут повышает повышают снижает снижают
""".split())
_MATCH_STOP = _STOP | _RELATION
_BROAD = {"science", "technology", "ai", "ии", "biology", "health", "что-то", "something",
          "anything", "interesting", "new", "нового", "интересное", "интересного", "тема",
          "эффективно", "лучше", "лучший", "best", "better", "work", "технологии"}
_FAIR_ITEM = re.compile(r"\b(?:F[1-4]|A[12](?:\.[12])?|I[1-3]|R1(?:\.[1-3])?)\b", re.I)
_F1 = re.compile(
    r"^F1\s*[.:)\-]\s*(?:\(meta\)data|data and metadata) "
    r"(?:are assigned|must receive|must be assigned) a "
    r"(?:globally unique and persistent|persistent and globally unique) identifier[.!]?\s*$", re.I
)
_YEAR = r"(?:18|19|20)\d{2}"
_PUB = (r"(?:published|publication years?|papers?|studies|articles?|publications?|"
        r"опубликован\w*|публикаци\w*|стать[яиеюёйхм]*|статей|исследовани\w*)\s+")
_PAPER_NOUN = r"(?:papers?|articles?|publications?|стать[яиюеёйхм]*|статей|публикаци\w*|работ[ауыье])"
_DATED_PUBLICATION = re.compile(
    rf"\b{_PAPER_NOUN}\s+(?:(?:published\s+)?in\s+)?({_YEAR})(?:\s+года)?\b"
    rf"|\b({_YEAR})\s+{_PAPER_NOUN}\b", re.I)
_COMPARE = re.compile(r"\b(?:compar\w*|contrast\w*|сравн\w*|сопостав\w*)\b", re.I)


def _compared_years(text):
    """Two dated publications, as distinct from two years when observations were made."""
    if not _COMPARE.search(text):
        return []
    years = list(dict.fromkeys(int(m[1] or m[2]) for m in _DATED_PUBLICATION.finditer(text)))
    return years if len(years) == 2 else []


def _tokens(text: str) -> list[str]:
    return re.findall(r"[^\W_]+(?:[.'’\-][^\W_]+)*", unicodedata.normalize("NFKC", text),
                      flags=re.UNICODE)


def _norm(term: str) -> str:
    term = term.casefold().replace("ё", "е")
    if len(term) > 5 and term.endswith("ies"):
        return term[:-3] + "y"
    if len(term) > 3 and term.endswith("s") and not term.endswith(("ss", "is", "us")):
        return term[:-1]
    return term


def _terms(text: str) -> set[str]:
    # Split hyphenated terms for matching while preserving them in the public query.
    words = _tokens(research_terms.canonical(text).replace("-", " "))
    return {_norm(word) for word in words if word.casefold() not in _MATCH_STOP}


def _gloss(text: str) -> str:
    text = research_terms.gloss(text)
    for pattern, replacement in _GLOSSES:
        text = re.sub(pattern, replacement, text, flags=re.I)
    return text


def _year_filter(text: str) -> tuple[int | None, int | None, str]:
    """Only remove dates introduced as publication filters. Study periods remain searchable."""
    ranged = re.search(_PUB + rf"(?:between|from|с|за|в период с?)?\s*({_YEAR})"
                       rf"(?:\s*г(?:ода|\.)?)?\s*(?:and|to|through|по|до|[-–—])\s*({_YEAR})",
                       text, re.I)
    if ranged:
        return int(ranged[1]), int(ranged[2]), text[:ranged.start()] + " " + text[ranged.end():]
    single = re.search(_PUB + rf"(since|from|after|before|through|in|с|после|до|за|в)"
                       rf"\s+({_YEAR})(?:\s+год(?:а|у)?)?\b", text, re.I)
    if single:
        modifier, year = single[1].lower(), int(single[2])
        low = high = None
        if modifier in {"since", "from", "с"}:
            low = year
        elif modifier in {"after", "после"}:
            low = year + 1
        elif modifier in {"before", "до"}:
            high = year - 1
        elif modifier == "through":
            high = year
        else:
            low = high = year
        return low, high, text[:single.start()] + " " + text[single.end():]
    return None, None, text


def _fair_item(question: str) -> str | None:
    # Restrict exact-item lookup to requests for the wording/meaning of one principle.
    items = {m.upper() for m in _FAIR_ITEM.findall(question)}
    if len(items) != 1 or not re.search(r"\bFAIR\b", question, re.I):
        return None
    rest = _FAIR_ITEM.sub(" ", question)
    vocabulary = set("fair principle principles guiding data management state require requirement "
                     "requirement definition define term stand stands meaning mean means findability "
                     "source word wording say says where said quote exactly located per принцип принципах "
                     "принципов принципы означает значат значит сформулирован сказано написано "
                     "пункт пункте пункта формулировка говорится определение требуется трактуется "
                     "источник ссылку данные данных найти понимать".split())
    remaining = [w for w in _tokens(rest) if w.lower() not in _STOP | vocabulary]
    return None if remaining else next(iter(items))


def _without_formatting(text: str) -> str:
    formatting = (r"in (?:one|a single|two) sentences?|in plain (?:english|language)|"
                  r"в (?:одном предложении|двух предложениях)|простыми словами|ответь кратко|briefly|кратко")
    citation_request = (r"(?:приведи(?:те)?|укажи(?:те)?|дай(?:те)?|покажи(?:те)?|назови(?:те)?)\s+"
                        r"(?:(?:прям\w*|точн\w*|конкретн\w*|первичн\w*)\s+)?"
                        r"(?:источник\w*|первоисточник\w*|ссылк\w*|doi|место\s+(?:у\s+авторов|в\s+(?:тексте|статье)))"
                        r"(?:\s+на\s+(?:статью|публикацию|источник|первоисточник))?|"
                        r"(?:cite|give|provide|include)\s+(?:the\s+|a\s+|your\s+)?"
                        r"(?:(?:primary|original|exact)\s+)?(?:sources?|references?|citations?|doi|links?)")
    return re.sub(r"\b(?:" + formatting + "|" + citation_request + r")\b", " ", text, flags=re.I)


def _required_terms(text: str) -> list[str]:
    """Keep an explicitly named outcome and place from being lost to shared keywords."""
    required = set()
    # For English noun phrases the last content word usually names the outcome:
    # e.g. studies of dams and stream corridors do not establish stream temperature.
    match = re.search(r"\b(?:affects?|influences?|(?:increas|decreas|reduc|improv)es?|"
                      r"(?:impact|effects?)\s+of\s+.+?\s+on|effect\s+на)\s+(.+)", text, re.I)
    if match:
        outcome = re.split(r"\b(?:in|among|during|with|compared|versus|у|в|при|среди)\b",
                           match[1], maxsplit=1, flags=re.I)[0]
        words = [w for w in _tokens(research_terms.canonical(outcome)) if w.casefold() not in _MATCH_STOP]
        if words:
            required.add(_norm(words[-1]))
    # Proper names next to an explicit location preposition. Ignore grammatical
    # capitalisation of the first word in a question and ordinary lowercase nouns.
    for match in re.finditer(r"\b(?:in|across|within|в|во)\s+([A-ZА-ЯЁ][\w-]*)", text):
        required.update(_terms(match[1]))
    return sorted(required)


def _effect_subject(text: str) -> set[str]:
    match = re.search(r"\b(?:does|do|did|can|could|will|как)\s+(.+?)\s+"
                      r"(?:affect|impact|influence|increase|decrease|reduce|improve|alter|change|"
                      r"help|effect|меня\w*|измен\w*|повыш\w*|снижа\w*)\b|"
                      r"\b(?:effects?|impact|influence)\s+of\s+(.+?)\s+on\b", text, re.I)
    if not match:
        return set()
    subject = _terms(match[1] or match[2])
    return {term for term in subject if not re.search("[а-яё]", term)}


def _discovery_only(text: str) -> bool:
    # A list is a complete answer only if it is the requested output.
    if re.search(r"\b(?:summari[sz]e|explain|conclude|compare|synthesi[sz]e|"
                 r"(?:studies|papers|publications|articles)\s+(?:(?:that|which|have)\s+)*"
                 r"(?:found|reported|observed|demonstrated|suggested|showed|established)|"
                 r"(?:статьи|исследования|работы)\s+(?:(?:которые|уже)\s+)*(?:показали|обнаружили|установили)|"
                 r"(?:show|demonstrate|establish|prove) that|подтверждающ\w*|доказывающ\w*|"
                 r"what (?:did|do) (?:they|the researchers) (?:find|conclude)|"
                 r"объясни|сравни|обобщи|расскажи|сделай вывод|что (?:известно|выяснили))\b",
                 text, re.I):
        return False
    return bool(re.match(
        r"^(?:please\s+)?(?:find|show|list|identify|locate|give|suggest|which)\s+"
        r"(?:(?:me|the|some|open|source|available|recent|relevant|peer.reviewed)\s+)*"
        r"(?:datasets?|data sets?|software|tools?|source code|papers?|publications?|studies|articles?)\b|"
        r"^(?:пожалуйста[, ]+)?(?:найди|подбери|перечисли|покажи|поищи|дай|какие)\s+"
        r"(?:(?:мне|научные|научных|открытые|открытых|доступные|доступных|свежие|последние|"
        r"новые|подходящие)\s+)*(?:набор\w*\s+данных|датасет\w*|статьи|статей|статью|"
        r"работы|работ|исследования|публикации|исходный код|программное обеспечение)\b",
        text, re.I))


def plan(question: str, query_en: str | None = None) -> dict:
    """Plan a public bibliographic query. Clarify missing topics before calling any API."""
    text = " ".join(question.split())
    ru = bool(re.search(r"[А-Яа-яЁё]", text))
    content = research_terms.exclude_alternatives(_without_formatting(text))
    omit_reviews = r"\b(?:exclud(?:e|ing)|omit|without)\s+(?:(?:systematic|literature)\s+)?reviews?\b|\b(?:без|исключ\w*)\s+(?:систематическ\w*\s+)?обзор\w*\b"
    exclude_reviews = bool(re.search(omit_reviews, text, re.I))
    content = re.sub(omit_reviews, " ", content, flags=re.I)
    item = _fair_item(content)
    low, high, clean = _year_filter(content)
    compared_years = _compared_years(content)
    if compared_years:
        low = high = None
        # The registry verifies publication dates. Keep any dates attached to the measurements.
        clean = _DATED_PUBLICATION.sub(" ", content)
        clean = re.sub(r"^\s*(?:please\s+)?(?:compare|contrast|сравни(?:ть|те)?|сопостав(?:ь|ьте|ить))\b",
                       " ", clean, flags=re.I)
    kind = "publication"
    publication_about = re.search(r"\b(?:papers?|studies|articles?|publications?|reviews?)\s+"
                                  r"(?:about|on|of|evaluating|comparing)|"
                                  r"\b(?:стать\w+|работ\w*|исследовани\w*|публикаци\w*)\s+(?:о|об|про|по)\s|"
                                  r"^(?:how (?:do|does)|does|do|почему)\s", clean, re.I)
    if not publication_about and re.search(r"\b(?:datasets?|data sets?|датасет\w*|набор\w*\s+данных)\b", clean, re.I):
        kind = "dataset"
    elif not publication_about and re.search(r"\b(?:software|source code|open.source tools?|research code|"
                   r"исходн\w*\s+код\w*|программн\w*\s+обеспечени\w*|научн\w*\s+по)\b", clean, re.I):
        kind = "software"
    original = _gloss(clean) if ru else clean
    terms = _terms(original)
    clarification = None
    if (not terms or terms <= _BROAD or
            (len(terms) == 1 and next(iter(terms)) in {"f1", "fair"})):
        clarification = ("Какую тему или объект исследовать и что вы хотите узнать о нём?" if ru
                         else "Which topic or object should I research, and what would you like to learn about it?")
    if re.search(r"\b(?:this|that|the above) (?:method|approach|intervention|study|technology)|"
                 r"\b(?:этот|эта|тот|данный|такая)\s+(?:метод|подход|препарат|технология)\b", clean, re.I) and not query_en:
        clarification = ("О каком именно методе, объекте или исследовании идёт речь? "
                         "Укажите название или идентификатор." if ru else
                         "Which method, intervention or study are you referring to? Please give its name or identifier.")
    if low is not None and high is not None and low > high:
        clarification = ("Уточните первый и последний годы публикации." if ru
                         else "Which publication years should the search start and end with?")
    if query_en:
        search_text = research_terms.exclude_alternatives(" ".join(query_en.split()))
        if compared_years:
            search_text = _DATED_PUBLICATION.sub(" ", search_text)
        else:
            _, _, search_text = _year_filter(search_text)
    elif item:
        # Principle identifiers are short and ambiguous in general-purpose indexes.
        search_text = "FAIR guiding principles"
    else:
        search_text = original
    # The provider already receives a type filter, so don't require the words
    # "dataset" or "software" to occur in an actual product's bibliographic title.
    if kind in {"dataset", "software"}:
        search_text = re.sub(r"\b(?:(?:open(?:[ -]source)?)\s+)?(?:datasets?|data sets?|software)"
                             r"\s*(?:that\s+)?\b", " ", search_text, flags=re.I)
    keywords = [w for w in _tokens(search_text) if w.casefold() not in _STOP]
    # Keep case for acronyms and remove repeated search terms.
    search_query = " ".join(dict.fromkeys(keywords))
    query_terms = sorted(_terms(search_query))
    # query_en controls what is sent publicly. Locally, a short agent hint must
    # never remove an intervention, population, comparator or condition from proof.
    untranslated = sorted(word for word in terms if re.search("[а-яё]", word)) if ru else []
    measurement = research_terms.requires_measurement(original)
    if ru and query_en:
        proof_terms = terms | set(query_terms)
    else:
        proof_terms = terms
    subject = _effect_subject(original) or _effect_subject(search_text)
    required = set(_required_terms(search_text)) | set(_required_terms(original))
    if not query_terms and not clarification:
        clarification = ("Какие предметные слова, объект или явление должны войти в поиск?" if ru else
                         "Which subject words, object or phenomenon should the search include?")
    return {
        "language": "ru" if ru else "en", "question": text, "search_query": search_query,
        "kind": kind, "clarification": clarification, "year_from": low, "year_to": high,
        "compared_publication_years": compared_years,
        "discovery_only": _discovery_only(text),
        "exclude_reviews": exclude_reviews,
        "fair_item": item, "foundational_query": bool(item and not query_en),
        "query_terms": query_terms,
        "required_terms": [] if item else sorted(required),
        "subject_terms": [] if item else sorted(subject),
        "evidence_terms": sorted(proof_terms),
        "untranslated_terms": [] if item else untranslated,
        "requires_direct_measurement": measurement,
        "fallback_query": None if item else research_terms.pavement_fallback(set(query_terms)),
    }


def _rrf(record: dict) -> float:
    ranks = record.get("source_ranks") or {}
    return sum(1.0 / (60 + n) for n in ranks.values() if type(n) is int and n > 0)


def ranked(query_plan: dict, records: Iterable[dict]) -> list[dict]:
    """Keep plausible title matches, then sort by term coverage and independent route ranks."""
    terms = set(query_plan["query_terms"])
    if not terms or query_plan["clarification"]:
        return []
    scope = set(query_plan.get("evidence_terms", terms))
    scoped_pavement = research_terms.pavement_outcome(scope)
    subject = set(query_plan.get("subject_terms", ()))
    required = set(query_plan.get("required_terms", ()))
    scored = []
    for record in records:
        kind = query_plan["kind"]
        record_kind = record.get("kind")
        if query_plan.get("exclude_reviews") and (record_kind == "review" or
                re.search(r"\b(?:systematic|scoping|literature) review\b", record.get("title", ""), re.I)):
            continue
        if record_kind and kind in {"dataset", "software"} and record_kind != kind:
            continue
        if kind == "publication" and record_kind in {"dataset", "software", "other"}:
            continue
        raw_title = record.get("title") or ""
        title = _terms(raw_title)
        overlap = len(title & terms)
        if not research_terms.pavement_candidate(scope, title, raw_title):
            continue
        if {"outdoor", "indoor"} & scope and "outdoor" in scope and "indoor" not in scope:
            if "indoor" in title and "outdoor" not in title:
                continue
        if not scoped_pavement and len(subject & title) < min(2, len(subject)):
            continue
        if not scoped_pavement and not required <= title:
            continue
        if query_plan.get("fair_item") and not {"fair", "principle"} <= title:
            continue
        if not scoped_pavement and (overlap < min(2, len(terms)) or overlap * 2 < len(terms)):
            continue
        # For the wording of a named principle, prioritize a primary publication
        # from the separate foundational search before aggregating general lists.
        secondary = bool(query_plan.get("fair_item") and
                         (record_kind in {"review", "preprint", "correction", "retraction"} or
                          record.get("integrity", "unknown") != "unknown"))
        original_rank = ((record.get("source_ranks") or {}).get("europe_pmc", 1000)
                         if query_plan.get("foundational_query") else 0)
        scoped_metric = int(scoped_pavement and bool(title & scope & {"mrt", "heatexposure", "thermalcomfort"}))
        scored.append((secondary, original_rank, -scoped_metric, -overlap, -_rrf(record),
                       str(record.get("record_id") or record.get("id") or ""), record))
    return [entry[-1] for entry in sorted(scored, key=lambda entry: entry[:-1])]


def _clean_text(passage: dict) -> str:
    return " ".join((passage.get("text") or "").split())


def _observed_relationship(text: str, terms: set[str], subject: set[str]) -> bool:
    # The subject and result need to occur together. A nearby outcome from
    # another investigation cannot turn a protocol or a question into evidence.
    clauses = re.split(r"(?<=[.!?;])\s+|,\s*(?:and|but|yet|и|но)\s+|"
                       r"\b(?:whereas|while|although|тогда как)\b", text, flags=re.I)
    for sentence in clauses:
        if not terms <= _terms(sentence):
            continue
        # Mentioning the missing exposure in the same clause as a different
        # treatment's effect does not establish an effect of that exposure.
        absent = re.search(r"\b(?:no|without|absence of|без)\s+([\w -]+?)(?=[,.;:]|\s+and\s+|$)",
                           research_terms.canonical(sentence), re.I)
        if absent and subject & _terms(absent[1]):
            continue
        active = re.search(r"\b(?:increased|decreased|reduced|raised|lowered|improved)\b", sentence, re.I)
        if active and subject:
            actor = re.split(r"[,;]|\band\b", sentence[:active.start()], flags=re.I)[-1]
            # Permit effects expressed from the outcome's perspective (e.g.
            # 'MRT increased over reflective pavement'). A named third actor
            # after a scope clause cannot inherit the preceding treatment.
            if not subject <= _terms(actor):
                after = sentence[active.end():]
                if not subject <= _terms(after) or not (terms - subject) & _terms(actor):
                    continue
                if not re.match(r"\s+(?:over|above|with|under|by|during|after|following|in|among|from|on|at)\b",
                                after, re.I):
                    continue
                # "Water loss was reduced by windbreaks in mulched plots"
                # identifies a different actor, even though the exposure is
                # mentioned later as a property of the plots.
                by = re.match(r"\s+by\s+([^,;]+?)(?=\s+(?:in|at|with|among|on|under)\b|[.!?]|$)", after, re.I)
                if by and not subject <= _terms(by[1]) and not re.search(r"\d|percent", by[1], re.I):
                    continue
        if re.search(r"\b(?:not (?:assessed|examined|measured|evaluated|investigated|tested)|"
                     r"did not (?:assess|examine|measure|evaluate|investigate|test)|"
                     r"neither\b.*?\b(?:was|were) (?:assessed|measured|evaluated|examined)|"
                     r"не (?:изучал\w*|оценивал\w*|проверял\w*|измерял\w*))\b", sentence, re.I):
            continue
        if re.search(r"\b(?:we (?:aim|hypothesi[sz]|sought|speculat|propos|expect|anticipat|predict)\w*|"
                     r"(?:our|the|a|this|its) (?:aim|goal|purpose|hypothesis|objective)|"
                     r"expected|hypothesi[sz]ed|anticipated|predicted|"
                     r"(?:assess\w*|test\w*|determin\w*|investigat\w*|evaluat\w*) (?:whether|if)|"
                     r"(?:might|could|would|may) (?:be (?:improved|reduced|higher|lower)|improve|reduce)|"
                     r"ожида(?:ли|лось)|предполагал\w*|целью)\b", sentence, re.I):
            continue
        if re.search(r"\b(?:increased|decreased|reduced|improved|associated|differed|correlated|"
                     r"raised|lowered|cooled|warmed|declined|fell|rose|"
                     r"(?:was|were|had) (?:significantly )?(?:lower|higher)|no (?:difference|effect)|"
                     r"did not (?:affect|differ|change)|увеличил\w*|уменьшил\w*|повысил\w*|"
                     r"снизил\w*|различал\w*|(?:был\w*|стал\w*) (?:выше|ниже))\b", sentence, re.I):
            return True
    return False


def _counted_noun(question: str) -> str | None:
    """Recognize counts of items actually used in one study's methods."""
    match = re.search(r"\bhow many ([\w -]+?) (?:were|was) "
                      r"(?:used|installed|deployed|enrolled|sampled|measured|recorded)\b",
                      question, re.I)
    if not match:
        return None
    noun = _norm(match[1].split()[-1])
    return None if noun in {"study", "paper", "article", "trial", "publication"} else noun


def _has_count(text: str, noun: str, terms: set[str]) -> bool:
    cardinal = r"(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)"
    counted = rf"\b{cardinal}\s+(?:(?:independent|separate|individual|calibrated)\s+)*(\w+)"
    for sentence in re.split(r"(?<=[.!?;])\s+", text):
        if terms <= _terms(sentence) and not re.search(
                r"\b(?:might|may|could|would|should|planned|expected|not|no|target|hypothesis)\b",
                sentence, re.I):
            if any(_norm(m[1]) == noun for m in re.finditer(counted, sentence, re.I)):
                return True
    return False


def select_evidence(query_plan: dict, record: dict, passages: Iterable[dict]) -> dict | None:
    """Select one licensed excerpt returned by the reader; never infer results from a title."""
    title = (record.get("title") or "").lower()
    if record.get("integrity") in {"retracted", "withdrawn", "retraction_notice", "expression_of_concern", "correction_notice"}:
        return None
    status = str(record.get("status", "")) + " " + str(record.get("integrity_status", ""))
    if re.search(r"\b(?:retracted|withdrawn|retraction|withdrawal|expression of concern)\b",
                 title + " " + status, re.I):
        return None
    item = query_plan.get("fair_item")
    if item and not {"fair", "principle"} <= _terms(title):
        return None
    terms = set(query_plan.get("evidence_terms", query_plan["query_terms"]))
    direct = query_plan.get("requires_direct_measurement")
    if direct:
        terms -= {"direct", "fieldwork", "measurement", "observation"}
    if query_plan["clarification"] or not terms:
        return None
    question = query_plan["question"]
    counted = _counted_noun(question)
    # An arbitrary paragraph cannot establish a pooled or quantitatively comparable estimate.
    if not counted and re.search(r"\b(?:how (?:much|many)|by what (?:percent\w*|amount)|effect size|"
                 r"на сколько|насколько|сколько|размер\w* эффект\w*|процент\w*)\b", question, re.I):
        return None
    causal = bool(re.search(r"\b(?:affect\w*|effect\w*|impact\w*|influence\w*|reduc\w*|"
                            r"help\w*|alter\w*|change\w*|измен\w*|меня\w*|повыш\w*|"
                            r"increas\w*|decreas\w*|improv\w*|higher|lower|"
                            r"associat\w*|relationship|compar\w*|влия\w*|эффект\w*|связан\w*|"
                            r"сравн\w*|улучш\w*|снижа\w*)\b", question, re.I))
    results = []
    for passage in passages:
        text = _clean_text(passage)
        section = str(passage.get("section") or "").casefold()
        if (not text or not passage.get("locator") or text.endswith(("…", "...")) or
                passage.get("requires_context_review") or
                re.search(r"\b(?:background|introduction|limitations|previous studies|references|"
                          r"objectives?|hypotheses|aims?)\b", section)):
            continue
        if item:
            # References to an item are not its defining statement.
            if not re.match(rf"^{re.escape(item)}\s*[.:)\-]\s*\S", text, re.I):
                continue
            if item == "F1" and not _F1.search(text):
                continue
            return passage
        words = _terms(text)
        if not terms <= words:
            continue
        if counted and not _has_count(text, counted, terms):
            continue
        if direct and not research_terms.measured_in_source(text, "mrt" if "mrt" in terms else None):
            continue
        if causal and not _observed_relationship(text, terms, set(query_plan.get("subject_terms", ()))):
            continue
        if causal and re.search(r"\b(?:methods?|protocol|background|introduction|eligibility|aims?)\b",
                                section):
            continue
        weight = int(any(word in section for word in ("result", "finding", "conclusion", "результат")))
        results.append((-weight, len(text), str(passage["locator"]), passage))
    return min(results, key=lambda entry: entry[:-1])[-1] if results else None


def summarize(query_plan: dict, passage: dict) -> str:
    """Translate only the recognized F1 statement. Otherwise preserve the source's own wording."""
    text = _clean_text(passage)
    if query_plan.get("fair_item") == "F1" and _F1.search(text):
        if query_plan["language"] == "ru":
            return "По принципу F1 данным и метаданным присваивают глобально уникальный и постоянный идентификатор."
        return "Under F1, data and metadata are assigned a globally unique and persistent identifier."
    return text
