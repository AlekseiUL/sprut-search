"""Choose a specialist operation only when the input supplies its required identifiers."""
import re
from urllib.parse import urlencode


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
    if re.search(r"\bgithub\b", text, flags):
        repo = re.search(r"(?<![\w/.-])([A-Za-z0-9][\w.-]{0,38}/[\w.-]+)", text)
        if url := re.search(r"github\.com/([\w.-]+/[\w.-]+)", text, flags):
            repo = url
        if repo:
            method = "latest_release" if re.search(r"releases?|релиз\w*|выпуск\w*", text, flags) else "resolve"
            return "github", method, repo[1].rstrip(".,;")
    if re.search(r"World Bank|Всемирн\w+ банк\w*", text, flags):
        series = re.search(r"\b([A-Z]{1,5}(?:\.[A-Z0-9]{1,10})+)\b", text)
        year = re.search(r"\b((?:18|19|20)\d{2})\b", text)
        if series and year:
            country = re.search(r"\b([A-Z]{3})\b", text.replace(series[0], ""))
            country_value = country[1] if country else text
            return "world_bank", "observation", f"{country_value}/{series[1]}/{year[1]}"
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
