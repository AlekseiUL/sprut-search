"""Translate a point observation into World Bank inputs without changing its scope."""
from functools import lru_cache
from importlib.resources import files
import json
import re


_BANK = r"(?:World Bank|Всемирн\w+ банк\w*)"
_SOURCE = re.compile(r"(?:(?:according to|using|from|per|in|у|по(?: (?:данным|оценк[еаи]|статистике))?)\s+)?"
                     r"(?:the\s+)?" + _BANK + r"(?:\s+(?:data|indicators?))?", re.I)
_YEAR = r"\b(?:18|19|20)\d{2}\b"
_PERIOD = re.compile(r"(?:\b(?:in|for|during|в|за|на)\s+)?" + _YEAR + r"(?:\s*(?:году|года|год|г\.))?", re.I)
_SERIES = re.compile(r"\b[A-Z]{1,5}(?:\.[A-Z0-9]{1,10})+\b")
_POPULATION = (
    r"(?:(?:what (?:was|is)|how large (?:was|is)) (?:the )?)?(?:total )?population(?: size)? (?:of|in) (.+)",
    r"(?:what (?:was|is) )?(.+?)[’']s (?:total )?population",
    r"how many (?:people|residents|inhabitants) (?:live[ds]?|reside[ds]?|were living|are living|were there|are there) in (.+)",
    r"(?:какова|какая|какой) (?:была? )?(?:общая )?численность населения (?:в |во )?(.+)",
    r"(?:(?:какое|каким) (?:было? )?)?(?:численность населения|население) (?:было )?(?:в |во )?(.+)",
    r"сколько (?:человек|людей|жителей) (?:там )?(?:(?:было|жил[ои]|проживал[ои]|жив[уёе]т|прожива[ею]т) )?(?:в|во) (.+)",
)
_DATA_QUESTION = re.compile(r"населен|жител|сколько (?:человек|людей)|\bpopulation\b|how many (?:people|inhabitants|residents)", re.I)
# A research question or an explicitly different source keeps the ordinary search route.
_RESEARCH = re.compile(r"\b(?:stud(?:y|ies)|papers?|literature|cohort|trial|research|survey|census|"
                       r"исследован\w*|стать[яеию]|публикац\w*|перепис\w*|по данным|according to|according|"
                       r"почему|why|what explains|how did|как измени\w*)\b", re.I)
_NONPOINT = re.compile(r"\b(?:since|before|after|between|from|until|through|после|до|с|между)\s+" + _YEAR +
                       r"|\b\d{4}[-/]\d{1,2}\b|\b(?:today|yesterday|forecast|projection|сегодня|прогноз\w*)\b", re.I)
_QUALIFIED = re.compile(r"\b(?:рост\w*|прирост\w*|плотност\w*|дол[яию]|процент\w*|городск\w*|сельск\w*|женщин\w*|"
                        r"мужчин\w*|дет[ией]\w*|пациент\w*|болезн\w*|возраст\w*|density|growth|rate|share|percent\w*|"
                        r"urban|rural|female|male|women|men|children|adult\w*|aged?|patient\w*|diagnosed)\b", re.I)


class Clarification(ValueError):
    """The question needs a year, geography or more precise indicator."""


def route(text):
    named = bool(re.search(_BANK, text, re.I))
    series = _SERIES.search(text) if named else None
    stripped = _SOURCE.sub(" ", text)
    if _RESEARCH.search(stripped):
        return None
    if not series and not _DATA_QUESTION.search(stripped):
        return None
    ru = bool(re.search("[а-яё]", text, re.I))
    series_question = ("Какой показатель Всемирного банка нужен и в каких единицах? Можно указать название ряда или его код."
                       if ru else "Which World Bank measure and units do you need? Its series name or code is enough.")
    if series and len(set(_SERIES.findall(text))) > 1:
        raise Clarification(series_question)
    if not series and _QUALIFIED.search(stripped):
        if named:
            raise Clarification(series_question)
        return None
    years = re.findall(_YEAR, text)
    cleaned = _PERIOD.sub(" ", stripped)
    if series:
        cleaned = re.sub(re.escape(series[0]) + r"(?:\s+series\b)?", " ", cleaned)
    cleaned = " ".join(cleaned.strip(" ,;:.!?–—").split())
    cleaned = re.sub(r"^(?:(?:скажи|подскажи)(?:те)?(?:,? пожалуйста)?|пожалуйста|"
                     r"(?:please )?tell me|please)[, ]+", "", cleaned, flags=re.I)
    country_question = ("Для какой одной страны нужно значение? Можно указать её название."
                        if ru else "Which one country should I look up? Its name is enough.")
    if re.fullmatch(r"(?:(?:what (?:was|is) the )?(?:total )?population|"
                    r"(?:какова (?:была )?)?численность населения|население)", cleaned, re.I):
        raise Clarification(country_question if years else period_question + " " + country_question)
    country = None
    for pattern in _POPULATION:
        match = re.fullmatch(pattern, cleaned, re.I)
        if match:
            country = match[1].strip(" ,;:.!?–—")
            break
    if series and not country:
        # Preserve the explicit series. A free-form country phrase is resolved
        # locally against the provider catalogue; nothing forwards this text.
        parts = re.split(r"\b(?:for|in|для|в|во)\s+", cleaned, maxsplit=1, flags=re.I)
        if len(parts) == 2 and re.search(r"\b(?:and|or|compare|versus|between|и|или|сравни\w*)\b", parts[0], re.I):
            raise Clarification(country_question)
        country = parts[-1]
    if country is None:
        if named:
            raise Clarification(series_question)
        return None
    if len(set(years)) != 1 or _NONPOINT.search(stripped):
        if not years:
            raise Clarification("За какой год нужно значение?" if ru else "Which year should I look up?")
        raise Clarification("Какой год из этого периода проверить первым?" if ru
                            else "Which year in this period should I look up first?")
    return "world_bank", "observation", f"{country}/{series[0] if series else 'SP.POP.TOTL'}/{years[0]}"


@lru_cache(maxsize=1)
def _russian_labels():
    raw = files("sprut_search").joinpath("data", "territories-ru.json").read_text(encoding="utf-8")
    return json.loads(raw)["territories"]


def _words(text):
    return re.findall(r"[^\W_]+", text.casefold().replace("ё", "е"))


def _russian_forms(word):
    # Generate common case forms from the official label; comparison still
    # requires every word and a unique country in the provider catalogue.
    forms = {word}
    endings = [("ия", ("ии", "ию")), ("ая", ("ой", "ую")), ("яя", ("ей", "юю")),
               ("ые", ("ых",)), ("ие", ("их",)), ("ы", ("ах", "ов")),
               ("а", ("ы", "и", "е", "у")), ("я", ("и", "е", "ю")),
               ("й", ("е", "я")), ("ь", ("и", "я", "е"))]
    for ending, alternatives in endings:
        if word.endswith(ending) and len(word) > len(ending):
            forms.update(word[:-len(ending)] + item for item in alternatives)
            break
    else:
        if len(word) > 2 and word[-1] in "бвгджзклмнпрстфхцчшщ":
            forms.update((word + "е", word + "а"))
    return forms


def country_ids(phrase, records):
    # Existing callers may supply an explicit-series question or the country
    # after "for". Retain whole names, including conjunctions and hyphens.
    phrase = re.sub(r"^(?:what about|(?:найди|покажи)\s*(?:значение\s*)?(?:для|в)|(?:find|show)(?: the value)? for|для|for)\s+",
                    "", phrase.strip(), flags=re.I)
    phrases = _words(phrase)
    if not phrases:
        return set()
    if phrases[0] == "the":
        phrases = phrases[1:]
    russian = bool(re.search("[а-яё]", phrase, re.I))
    labels = _russian_labels() if russian else {}
    matches = set()
    for row in records:
        if row.get("region", {}).get("id") == "NA":
            continue
        if len(phrases) == 1 and phrases[0] == str(row["id"]).casefold():
            matches.add(row["id"])
            continue
        names = labels.get(row.get("iso2Code"), ()) if russian else (row.get("name", ""),)
        for name in names:
            words = _words(name)
            if not russian and words[-1:] == ["the"]:
                words = words[:-1]
            if len(words) != len(phrases) or not words:
                continue
            if phrases == words or (russian and all(actual in _russian_forms(word)
                                                     for actual, word in zip(phrases, words))):
                matches.add(row["id"])
                break
    return matches
