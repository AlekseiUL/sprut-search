"""Small bilingual glossary. Search expansion is distinct from proof of a measured quantity."""
import re
import unicodedata


_CYRILLIC_LATIN = dict(zip("абвгдеёжзийклмнопрстуфхцчшщъыьэюя",
                           "a b v g d e e zh z i i k l m n o p r s t u f kh ts ch sh shch _ y _ e yu ya".split()))


def romanized(word):
    """Normalize a public place or author name for matching across alphabets."""
    value = "".join(_CYRILLIC_LATIN.get(c, c) for c in word.casefold()).replace("_", "")
    return "".join(c for c in unicodedata.normalize("NFKD", value) if not unicodedata.combining(c))


# The long phrases go first. Public API queries use ordinary scientific terminology.
_GLOSSES = (
    (r"(?:средн\w*\s+(?:радиационн\w*|лучист\w*|радиантн\w*)\s+температур\w*|"
     r"средн\w*\s+температур\w*\s+(?:излучени\w*|радиаци\w*))", "mean radiant temperature"),
    (r"температур\w*\s+воздуха", "air temperature"),
    (r"температур\w*\s+(?:поверхност\w*|покрыти\w*)", "surface temperature"),
    (r"(?:прохладн\w*|холодн\w*)\s+(?:дорожн\w*\s+)?покрыти\w*", "cool pavement"),
    (r"(?:дорожн\w*|уличн\w*|тротуарн\w*)\s+покрыти\w*", "pavement"),
    (r"покрыти\w*\s+(?:дорог\w*|тротуар\w*)", "pavement"),
    (r"(?:городск\w*\s+)?дорог(?:а|и|ам|ах|у|ой)?", "road"),
    (r"(?:(?:высок\w*|повышенн\w*|больш\w*)\s+альбедо|"
     r"(?:высок\w*\s+)?(?:отражательн\w*\s+способност\w*))", "high albedo"),
    (r"(?:светлоокрашенн\w*|светл\w*|светоотраж\w*|высокоотраж\w*|отражающ\w*)", "reflective"),
    (r"альбедо", "albedo"),
    (r"асфальт\w*|мощени\w*|тротуар\w*", "pavement"),
    (r"покрыти\w*", "surface"),
    (r"(?:на\s+(?:высоте|уровне)\s+)?пешеход\w*(?:\s+уровн\w*)?", "pedestrian"),
    (r"(?:на\s+открытом\s+воздухе|на\s+улиц\w*|вне\s+помещени\w*|уличн\w*)", "outdoor"),
    (r"(?:в\s+тени|затененн\w*|тенист\w*)", "shade"),
    (r"(?:на\s+(?:прямом\s+)?солнце|под\s+прям\w*\s+солнечн\w*\s+луч\w*|"
     r"без\s+тени|солнечн\w*\s+(?:погод\w*|дн\w*))", "sunlight"),
    (r"(?:дн[её]м|дневн\w*\s+время)", "daytime"),
    (r"летом|летн(?:ий|яя|ее|ие|их|ем|его|ей|юю|ими)", "summer"),
    (r"жарк\w*\s+(?:день|дн\w*)", "hot days"),
    (r"городск\w*", "urban"),
    (r"(?:теплов\w*|термическ\w*)\s+комфорт\w*", "thermal comfort"),
    (r"(?:теплов\w*|термическ\w*)\s+нагрузк\w*", "heat exposure"),
    (r"(?:прям\w*\s+)?(?:полев\w*|натурн\w*)\s+(?:замер\w*|измерени\w*|наблюдени\w*|эксперимент\w*|исследовани\w*)", "field measurements"),
    (r"(?:прям\w*|фактическ\w*)\s+(?:измерени\w*|замер\w*|наблюдени\w*)", "direct measurements"),
    (r"бел\w*\s+шум\w*", "white noise"),
    (r"засушлив\w*\s+(?:год\w*|лет)", "dry years"),
    (r"мульч\w*", "mulch"), (r"урожайност\w*|урожай\w*", "yield"),
    (r"вишн\w*|черешн\w*", "cherry"),
)
# Use a single internal token for synonymous expressions, without conflating a
# measurement with a neighbouring one. Cool pavements may use non-optical mechanisms.
_EQUIVALENTS = (
    (r"mean (?:radiant|radiative|radiation) temperatur(?:e|es)|t\s*[_-]?\s*mrt|mrt", "mrt"),
    (r"high(?:er)?[ -](?:(?:solar|surface)[ -])?(?:albedo|reflectance|reflectivity)|"
     r"light[ -]colou?red|light[ -]colou?r|solar[ -]reflective|highly[ -]reflective", "reflective"),
    (r"(?:road|street|asphalt|paved)[ -]surfaces?|roadways?|pavements?|paving|asphalt|sidewalks?", "pavement"),
    (r"pedestrian[ -](?:level|height|scale)|human[ -](?:height|biometeorology)|pedestrians?", "pedestrian"),
    (r"outdoors?|open[ -]air", "outdoor"),
    (r"indoors?|enclosed spaces?|office interiors?", "indoor"),
    (r"direct (?:sunlight|sun|solar radiation)|full sun|unshaded|sunlit|sunny|sunshine", "sunlight"),
    (r"shaded|shading|in the shade", "shade"),
    (r"daylight hours|during the day|daytime hours", "daytime"),
    (r"(?:(?:in[ -]situ|on[ -]site|field)[ -](?:measurements?|observations?|stud(?:y|ies)|experiments?|campaign))", "fieldwork"),
    (r"thermal comfort|thermal discomfort", "thermalcomfort"),
    (r"(?:pedestrian|human) heat exposure", "pedestrian heatexposure"),
    (r"(?:heat|thermal|radiant heat|radiative heat) (?:exposure|stress|load)", "heatexposure"),
    (r"(?:dry|drier|drought|low[ -]rainfall) years?", "dry year"),
    (r"mulch(?:es|ing|ed)?", "mulch"),
)


def _replace(text, replacements):
    for pattern, term in replacements:
        text = re.sub(r"\b(?:" + pattern + r")\b", term, text, flags=re.I)
    return text


def gloss(text):
    return _replace(text, _GLOSSES)


def canonical(text):
    text = unicodedata.normalize("NFKC", text)
    text = re.sub("[‐‑‒–—−]", "-", text)
    return _replace(text, _EQUIVALENTS)


def exclude_alternatives(text):
    """An alternative explicitly ruled out by the user is not a required outcome."""
    # Preserve a later comma-delimited clause and time/setting qualifiers.
    return re.sub(r"(?:,?\s+(?:rather than|as opposed to|as distinct from|instead of|"
                  r"а\s+не|вместо)\s+|[,(;]\s*(?:not|не)\s+)"
                  r"(?:(?!\s+(?:during|among|when|under|летом|зимой|при|среди)\b)[^,.!?;)])+",
                  " ", text, flags=re.I)


def pavement_candidate(scope, title_terms, title):
    """Check for the intervention and an outcome that could contain MRT observations."""
    if not pavement_outcome(scope):
        return True
    if "pavement" not in title_terms:
        # Authors also describe reflective road materials as urban ground surfaces.
        if not re.search(r"\b(?:urban|ground) surfaces?\b", title, re.I):
            return False
    if "indoor" in title_terms and ("outdoor" not in title_terms or
            re.search(r"\bindoor (?:mrt|thermalcomfort|heatexposure)\b", canonical(title), re.I)):
        return False
    if {"reflective", "cool", "albedo"} & scope:
        if not {"reflective", "cool", "albedo", "reflectance", "reflectivity"} & title_terms:
            return False
    return bool({"mrt", "thermalcomfort", "heatexposure"} & title_terms or
                re.search(r"\b(?:heat mitigation|mitigat\w* (?:urban )?heat)\b", title, re.I))


def pavement_outcome(scope):
    return ("pavement" in scope and ("mrt" in scope or
            ("pedestrian" in scope and bool({"heatexposure", "thermalcomfort"} & scope))))


def related_measurements(scope):
    if pavement_outcome(set(scope)):
        return {"cool": {"reflective", "albedo"}, "heatexposure": {"mrt"}}
    return {}


def pavement_titles(public_scope):
    # Reflective pavements are one intervention in this family. Candidate discovery
    # can include them even though a finding must still identify the actual material.
    if ("pavement" in public_scope and "pedestrian" in public_scope and
            {"mrt", "heatexposure", "thermalcomfort"} & public_scope and
            {"reflective", "cool", "albedo"} & public_scope):
        return "reflective pavements heat mitigation"


def pavement_fallback(public_scope):
    """Broaden the measured endpoint only for discovery; use public query terms exclusively."""
    if not {"pavement", "mrt"} <= public_scope:
        return None
    modifier = next((t for t in ("reflective", "cool", "albedo") if t in public_scope), "")
    population = "pedestrian " if "pedestrian" in public_scope else ""
    return f"{modifier} pavement {population}thermal comfort".strip()


def requires_measurement(text):
    return bool(re.search(r"\b(?:fieldwork|direct(?:ly)? (?:measure\w*|observ\w*)|"
                          r"(?:measured|observed) directly|in[ -]situ measurements?)\b",
                          canonical(text), re.I))


def measured_in_source(text, metric=None):
    for sentence in re.split(r"(?<=[.!?])\s+|;", canonical(text)):
        if metric and not re.search(r"\b" + re.escape(metric) + r"\b", sentence, re.I):
            continue
        if re.search(r"\b(?:simulat\w*|model(?:l?ed|s?|ing|ling)|predict\w*|"
                     r"propos\w*|hypothesi\w*|to be measured|were not measured)\b", sentence, re.I):
            continue
        if re.search(r"\b(?:we (?:directly )?(?:measured|recorded|monitored)|"
                     r"(?:was|were) (?:directly )?(?:measured|recorded|monitored)|"
                     r"fieldwork (?:showed|revealed|indicated|recorded)|"
                     r"(?:radiometers?|thermometers?|sensors?) (?:recorded|showed|measured))\b",
                     sentence, re.I):
            return True
    return False
