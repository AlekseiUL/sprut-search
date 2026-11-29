"""Compare both reported endpoints when the complete statement surrounding them agrees."""

import re
from decimal import Decimal

from .quantities import _quantity


_NUMBER = r"[+−-]?(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)(?:[eE][+−-]?[0-9]{1,3})?"
_UNIT = (r"(?:(?:million|billion|млн|млрд)\s+)?(?:metric\s+)?"
         r"[a-zA-Zа-яА-Яµμ°]+(?:[/][a-zA-Zа-яА-Яµμ]+[²³23]?)?")
_RANGE = re.compile(
    rf"(?<![\w.,])(?P<lower>{_NUMBER})\s*(?:(?P<first_unit>{_UNIT})\s*)?"
    rf"(?:[–—-]|\bto\b)\s*(?P<upper>{_NUMBER})\s*(?P<unit>{_UNIT})(?![\w/²³⁻^])"
)


def intervals(text):
    for match in _RANGE.finditer(text):
        unit = match["unit"]
        low = _quantity(match["lower"] + " " + (match["first_unit"] or unit))
        high = _quantity(match["upper"] + " " + unit)
        if (low and high and low["base_unit"] == high["base_unit"]
                and Decimal(low["base_value"]) <= Decimal(high["base_value"])):
            yield text[:match.start()] + "{range}" + text[match.end():], (low, high)


def compare_bounds(reported, proposed):
    if reported[0]["base_unit"] != proposed[0]["base_unit"]:
        return None
    pairs = [(Decimal(source["base_value"]), Decimal(draft["base_value"]))
             for source, draft in zip(reported, proposed)]
    if any(a != b for a, b in pairs):
        # Near equality can result from rounding. A unit substitution can
        # change just one explicitly labelled endpoint (including a mixed-unit range).
        if any(x["unit"] != y["unit"] and a and b and
               max(abs(a), abs(b)) >= 10 * min(abs(a), abs(b))
               for (a, b), x, y in zip(pairs, reported, proposed)):
            return "different_range"
        return None
    for (original, candidate), draft in zip(pairs, proposed):
        if "." in draft["value"] and len(candidate.as_tuple().digits) > len(original.as_tuple().digits):
            return None
    return "same_statement"


def same_frame(claim, statement):
    proposed, observed = list(intervals(claim)), list(intervals(statement))
    if len(proposed) != 1 or len(observed) != 1 or proposed[0][0] != observed[0][0]:
        return None
    reason = compare_bounds(observed[0][1], proposed[0][1])
    if reason == "different_range" and not explicit_bounds(proposed[0][0]):
        return None
    return reason


def explicit_bounds(frame):
    # A range can include both intervals, or extend beyond both. Contradiction
    # requires a statement giving the actual pair of endpoints for the measure.
    return bool(re.search(r"\b(?:ranged from|ranges from|range (?:was|is)) \{range\}|"
                          r"\b(?:weighing|weighed) \{range\} \(mean = ", frame, re.I))
