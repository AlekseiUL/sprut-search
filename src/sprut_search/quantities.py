"""Compare two explicitly supplied decimal quantities without fetching or endorsing a source."""
from __future__ import annotations

import re
import unicodedata
from decimal import Decimal


# Powers are exact multiples of ten in SI base units. Spellings are case-sensitive.
# L uses m³ so e.g. a concentration expressed in mg/L and g/m³ can be compared.
_UNITS = {
    "g": ((("kg", 1),), -3),
    "t": ((("kg", 1),), 3),
    "m": ((("m", 1),), 0),
    "s": ((("s", 1),), 0),
    "L": ((("m", 3),), -3),
    "cd": ((("cd", 1),), 0),
    "mol": ((("mol", 1),), 0),
    "K": ((("K", 1),), 0),
    "Pa": ((("kg", 1), ("m", -1), ("s", -2)), 0),
    "W": ((("kg", 1), ("m", 2), ("s", -3)), 0),
}
_PREFIX = {"": 0, "n": -9, "µ": -6, "μ": -6, "u": -6, "m": -3, "c": -2, "k": 3, "M": 6, "G": 9}
_RU_UNITS = {"г": "g", "м": "m", "с": "s", "л": "L", "кд": "cd", "моль": "mol", "К": "K",
             "Па": "Pa", "Вт": "W", "т": "t"}
_RU_PREFIX = {"": 0, "н": -9, "мк": -6, "м": -3, "с": -2, "к": 3, "М": 6, "Г": 9}
_SYMBOLS = {}
for unit, (dimension, scale) in _UNITS.items():
    for prefix, power in _PREFIX.items():
        _SYMBOLS[prefix + unit] = (dimension, scale + power)
for spelling, unit in _RU_UNITS.items():
    dimension, scale = _UNITS[unit]
    for prefix, power in _RU_PREFIX.items():
        _SYMBOLS[prefix + spelling] = (dimension, scale + power)
# The litre can also be written with a lowercase Latin l.
for prefix in _PREFIX:
    _SYMBOLS[prefix + "l"] = _SYMBOLS[prefix + "L"]

# Keep angular measure separate from elapsed time. A bare "as" can mean attoseconds.
for shift, spellings in (
        (0, ("arcsec", "arcsecond", "arcseconds")),
        (-3, ("mas", "marcsec", "milliarcsecond", "milliarcseconds")),
        (-6, ("μas", "µas", "uas", "μarcsec", "µarcsec", "uarcsec", "microarcsecond", "microarcseconds"))):
    for spelling in spellings:
        _SYMBOLS[spelling] = ((("arcsec", 1),), shift)

_NUMBER = re.compile(r"(?P<value>[+−-]?(?:[0-9]+(?:[.,][0-9]+)?|[.][0-9]+)(?:[eE][+−-]?[0-9]{1,3})?)"
                     r"\s*(?P<unit>[^\d\s].*)")
_POWER = r"(?:\^\(([23])\)|\^([23])|([23])|([²³]))?"
_TOKEN = re.compile(r"([a-zA-ZА-Яа-яЁёμµ]+)" + _POWER)
_INVERSE_AREA = re.compile(r"([a-zA-ZА-Яа-яЁёμµ]+)\s+(m|м)(?:⁻²|\^\(-2\)|\^-2|-2)")
_CANDELA_WORDS = re.compile(r"(микро|милли)?кандел(?:а|ы|у|е|ой)? на квадратный метр")
_EN_CANDELA = re.compile(r"(micro|milli)?candelas? per square met(?:er|re)")
_DEGREE_SCALES = {"°C": "°C", "°С": "°C", "°F": "°F"}
_TEMPERATURE_SCALES = {"°C", "°F", "K"}
_MAGNITUDES = {"million": 6, "billion": 9, "млн": 6, "млрд": 9}
_MASS_WORDS = {
    "tonne": "t", "tonnes": "t", "metric ton": "t", "metric tons": "t",
    "metric tonne": "t", "metric tonnes": "t", "тонна": "t", "тонны": "t", "тонн": "t",
    "kilogram": "kg", "kilograms": "kg", "килограмм": "kg", "килограмма": "kg", "килограммов": "kg",
    "gram": "g", "grams": "g", "milligram": "mg", "milligrams": "mg",
}
_PARSEC_PREFIXES = {"pc": 0, "пк": 0, "kpc": 3, "кпк": 3, "Mpc": 6, "Мпк": 6, "Gpc": 9, "Гпк": 9}
_EXPLANATIONS = {
    "equivalent": "Both supplied quantities have the same dimension and exact value after unit conversion.",
    "different_value": "The units are compatible but the signed values differ after unit conversion.",
    "different_dimension": "The two supplied units have different physical dimensions.",
    "unrecognized": "Supply one unambiguous signed decimal number and a supported unit on each side, "
                    "without a range, uncertainty, inequality or prose. Check the estimate and its uncertainty "
                    "separately, preserving the original uncertainty label. Use ungrouped digits and a decimal point.",
}


def _unit_parts(unit: str):
    literal = unicodedata.normalize("NFC", unit).replace("−", "-")
    literal = " ".join(literal.split())
    prefix, _, following = literal.partition(" ")
    if prefix in _MAGNITUDES:
        symbol = _MASS_WORDS.get(following, following)
        dimension, scale = _SYMBOLS.get(symbol, ((), 0))
        if dimension == (("kg", 1),):
            return "kg", scale + _MAGNITUDES[prefix]
        return None
    literal = _MASS_WORDS.get(literal, literal)
    if literal in _DEGREE_SCALES:
        return _DEGREE_SCALES[literal], 0
    if literal in _PARSEC_PREFIXES:
        return "pc", _PARSEC_PREFIXES[literal]
    words = _CANDELA_WORDS.fullmatch(literal) or _EN_CANDELA.fullmatch(literal)
    if words:
        prefix = {"микро": "µ", "micro": "µ", "милли": "m", "milli": "m", None: ""}[words[1]]
        literal = prefix + "cd/m²"
    inverse = _INVERSE_AREA.fullmatch(literal)
    if inverse:
        literal = inverse[1] + "/" + inverse[2] + "²"
    factors = literal.split("/")
    if len(factors) > 2:
        return None
    dims = {}
    scale = 0
    for index, factor in enumerate(factors):
        token = _TOKEN.fullmatch(factor.strip())
        if not token or token[1] not in _SYMBOLS:
            return None
        power = next((int(s.translate(str.maketrans("²³", "23"))) for s in token.groups()[1:] if s), 1)
        if index:
            power = -power
        dimension, shift = _SYMBOLS[token[1]]
        scale += power * shift
        for base, exponent in dimension:
            dims[base] = dims.get(base, 0) + power * exponent
    base_unit = " ".join(base if n == 1 else f"{base}^{n}" for base, n in sorted(dims.items()) if n) or "1"
    return base_unit, scale


def _quantity(expression):
    if not isinstance(expression, str) or len(expression) > 128:
        return None
    m = _NUMBER.fullmatch(expression.strip())
    if not m:
        return None
    # E.g. "1,234" could mean one thousand two hundred and thirty-four.
    if re.match(r"[+−-]?[1-9][0-9]{0,2},[0-9]{3}(?![0-9])", m["value"]):
        return None
    unit = _unit_parts(m["unit"])
    if unit is None:
        return None
    value = Decimal(m["value"].replace("−", "-").replace(",", "."))
    sign, digits, exp = value.as_tuple()
    base, scale = unit
    # Adjust the exponent directly, without rounding to Decimal's context.
    scaled = Decimal((sign, digits, exp + scale))
    return {"value": m["value"], "unit": m["unit"], "base_value": str(scaled), "base_unit": base}


def check_quantity(reported, draft) -> dict:
    """Compare the units and values only. The caller supplies the original literal and the draft."""
    source, candidate = _quantity(reported), _quantity(draft)
    explanation = None
    if source is None or candidate is None:
        comparison = "unrecognized"
    elif source["base_unit"] != candidate["base_unit"]:
        bases = {source["base_unit"], candidate["base_unit"]}
        if bases == {"pc", "m"}:
            comparison = "unrecognized"
            explanation = "Use parsec units on both sides. Conversion between parsecs and metres is not supported."
        elif bases <= _TEMPERATURE_SCALES:
            # An absolute temperature and a temperature change use different conversions.
            comparison = "unrecognized"
            explanation = ("Use the same temperature scale on both sides. A cross-scale comparison "
                           "requires knowing whether both values are temperatures or changes.")
        else:
            comparison = "different_dimension"
    elif Decimal(source["base_value"]) != Decimal(candidate["base_value"]):
        comparison = "different_value"
    else:
        comparison = "equivalent"
    return {"status": "invalid_input" if comparison == "unrecognized" else "ok", "comparison": comparison,
            "scope": "quantity_only", "reported": source, "draft": candidate, "http_requests": 0,
            "explanation": explanation or _EXPLANATIONS[comparison]}
