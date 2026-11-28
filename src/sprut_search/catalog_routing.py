"""Choose a specialist operation only when the input supplies its required identifiers."""
import re
from datetime import date
from urllib.parse import urlencode

from . import world_bank


_MONTHS = (
    ("january", "января"), ("february", "февраля"), ("march", "марта"), ("april", "апреля"),
    ("may", "мая"), ("june", "июня"), ("july", "июля"), ("august", "августа"),
    ("september", "сентября"), ("october", "октября"), ("november", "ноября"), ("december", "декабря"),
)
_MONTH_NUMBER = {word: i for i, names in enumerate(_MONTHS, 1) for word in names}
_MONTH = "|".join(_MONTH_NUMBER)
_DAY = re.compile(rf"\b(?:\d{{4}}-\d{{2}}-\d{{2}}|\d{{1,2}}\s+(?:{_MONTH})\s+\d{{4}}|"
                  rf"(?:{_MONTH})\s+\d{{1,2}},?\s+\d{{4}})\b", re.I)
_PLACE_WORD = r"[A-ZА-ЯЁ][a-zа-яёÀ-ÿ-]+"


def _event_route(text):
    if not re.search(r"\b(?:earthquake|землетрясени\w*)\b", text, re.I):
        return None
    if re.search(r"\b(?:papers?|stud(?:y|ies)|research|caus\w*|risk|hazard|prediction|"
                 r"исследован\w*|стать[яеию]|риск\w*|прогноз\w*|последств\w*)\b", text, re.I):
        return None
    if not re.search(r"\b(?:magnitude|time|UTC|origin|record|магнитуд\w*|врем\w*|запис\w*)\b", text, re.I):
        return None
    if re.search(r"\b(?:aftershocks?|foreshocks?|frequency|sequence|probabilit\w*|статистик\w*|"
                 r"повторн\w* толч\w*|афтершок\w*|форшок\w*|частот\w*|вероятност\w*)\b", text, re.I):
        return None
    ru = bool(re.search("[а-яё]", text, re.I))
    prompt = ("Укажите одну дату UTC и название места землетрясения, как в USGS, либо ID события."
              if ru else "Please give one UTC date and the event's place name as used by USGS, or its event ID.")
    dates = list(_DAY.finditer(text))
    if len(dates) != 1:
        raise world_bank.Clarification(prompt)
    stamp = dates[0][0].lower().replace(",", "")
    try:
        if "-" in stamp:
            day = date.fromisoformat(stamp)
        else:
            a, b, year = stamp.split()
            month, num = (a, b) if a in _MONTH_NUMBER else (b, a)
            day = date(int(year), _MONTH_NUMBER[month], int(num))
    except ValueError:
        raise world_bank.Clarification(prompt) from None
    cleaned = _DAY.sub(" ", text)
    # Only accept name phrases next to the event noun or a location preposition.
    # Arbitrary words from the surrounding question never become a location.
    places = []
    for pattern in (rf"(?i:\b(?:earthquake|землетрясени\w*)\s+(?:(?:near|in|at|в|на)\s+)?)({_PLACE_WORD}(?:\s+{_PLACE_WORD})*)",
                    rf"\b({_PLACE_WORD}(?:\s+{_PLACE_WORD})*)\s+(?i:earthquake)\b",
                    rf"(?i:\b(?:near|in|off|в|на)\s+)({_PLACE_WORD}(?:\s+{_PLACE_WORD})*)"):
        for match in re.finditer(pattern, cleaned):
            name = match[1].strip()
            if name not in places:
                places.append(name)
    if not places:
        raise world_bank.Clarification(prompt)
    return "usgs", "search", f"{day.isoformat()}/place:{', '.join(places)}"


def manual_url(source, value):
    # Only construct a browser link. Nothing visits it as part of the lookup.
    patent = re.search(r"\b(?:EP|US|WO)\s*[0-9]{4,12}(?:[A-Z]\d?)?\b", value, re.I)
    number = re.sub(r"\s+", "", patent[0].upper()) if patent else ""
    if source == "google_patents":
        return "https://patents.google.com/?" + urlencode({"q": number or value})
    if source == "espacenet":
        return "https://worldwide.espacenet.com/patent/search?" + urlencode({"q": "pn=" + number if number else value})
    if source == "google_scholar":
        return "https://scholar.google.com/scholar?" + urlencode({"q": value})
    if source == "wipo_patentscope":
        return "https://patentscope.wipo.int/search/en/search.jsf"
    return None


def route(question, directory=None):
    """Return (source, method, public value) or None for ordinary literature discovery."""
    text = question.strip()
    flags = re.I
    # Registry IDs are distinctive. Only dispatch questions about the registry entry
    # itself; an identifier embedded in a scientific efficacy question needs a paper.
    analytic = re.search(r"\b(?:effects?|affect\w*|cause\w*|influenc\w*|влия\w*|эффект\w*|причин\w*)\b", text, flags)
    if analytic:
        return None
    for name, pattern in (("google_patents", r"Google Patents"), ("espacenet", r"Espacenet"),
                          ("wipo_patentscope", r"PATENTSCOPE"), ("google_scholar", r"Google Scholar")):
        if re.search(pattern, text, flags):
            return name, "search", text
    named = [
        (r"\bNCT\d{8}\b", "clinicaltrials", "resolve"),
        (r"\barXiv\s*:\s*(\d{4}\.\d{4,5}(?:v\d+)?)", "arxiv", "resolve"),
        (r"\b(?:NASA\s+)?NTRS\s*[:#]?\s*(\d{8,12})\b", "nasa_ntrs", "resolve"),
        (r"\b(?:Wikidata|Викиданн\w*)\s*[:#]?\s*(Q[1-9]\d*)\b", "wikidata", "resolve"),
        (r"\b(?:dblp\b.{0,40}?)((?:journals|conf|books|series)/[A-Za-z0-9/_.-]+)", "dblp", "resolve"),
        (r"\b(?:Open Library|openlibrary.org/works/)\s*(OL\d+W)\b", "open_library", "resolve"),
    ]
    for pattern, source, method in named:
        match = re.search(pattern, text, flags)
        if match:
            value = match.group(match.lastindex or 0).rstrip(".,;")
            if source == "clinicaltrials" and re.search(r"\b(?:results? (?:posted|published)|"
                    r"(?:posted|published) results?|(?:есть ли|опубликован\w*) результат\w*)\b", text, flags):
                method = "results_status"
            return source, method, value.upper() if source in ("clinicaltrials", "wikidata", "open_library") else value
    if re.search(r"Common Crawl", text, flags):
        url = re.search(r"https?://[^\s<>]+", text)
        if url:
            return "common_crawl", "capture", url[0].rstrip(".,;")
    if ident := re.search(r"\boai:zenodo\.org:[1-9]\d*\b", text, flags):
        return "zenodo", "oai_record", ident[0].lower()
    if ident := re.search(r"INSPIRE(?:\s+HEP)?\s*[:#]?\s*(\d{1,10})\b", text, flags):
        return "inspire_hep", "resolve", ident[1]
    if re.search(r"\bOpenML\b", text, flags):
        ident = re.search(r"(?:\b(?:ID|номер\w*)\s*[#:=]?\s*|/d/)([1-9]\d*)\b", text, flags)
        if ident:
            return "openml", "resolve", ident[1]
    if re.search(r"\bUSGS\b|\bComCat\b", text, flags):
        event = re.search(r"\b((?:official|us|ak|nc|ci|nn|hv|uw|pr)[a-z0-9_-]*\d[a-z0-9_-]*)\b", text, flags)
        if event:
            return "usgs", "resolve", event[1]
        if event_search := _event_route(text):
            return event_search
    if re.search(r"\bgithub\b", text, flags):
        repo = re.search(r"(?<![\w/.-])([A-Za-z0-9][\w.-]{0,38}/[\w.-]+)", text)
        if url := re.search(r"github\.com/([\w.-]+/[\w.-]+)", text, flags):
            repo = url
        if repo:
            method = "latest_release" if re.search(r"releases?|релиз\w*|выпуск\w*", text, flags) else "resolve"
            return "github", method, repo[1].rstrip(".,;")
    if observation := world_bank.route(text):
        return observation
    if re.search(r"US Treasury|Fiscal Data", text, flags) and re.search(r"exchange|валют\w*|курс\w*", text, flags):
        day = re.search(r"\b\d{4}-\d{2}-\d{2}\b", text)
        return "us_treasury", "observation", day[0] if day else "latest"
    if directory and re.search(r"\b(?:release|version|build|релиз\w*|верси\w*|выпуск\w*)\b", text, flags):
        matches = []
        for source, entry in directory.items():
            names = [source.replace("_", " "), entry["name"], *entry.get("aliases", [])]
            if not any(len(name) >= 3 and re.search(r"(?<!\w)" + re.escape(name) + r"(?!\w)", text, flags)
                       for name in names):
                continue
            for name, op in entry["operations"].items():
                if op.get("example") in ("current", "latest") and (
                        "release" in name or "version" in name or name in ("manifest", "build")):
                    matches.append((source, name, op["example"]))
        if len(matches) == 1:
            return matches[0]
    return None
