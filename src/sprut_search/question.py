"""Separate explicitly supplied bibliographic identifiers from a natural-language question."""
import re

from .records import parse_id

_REFERENCE = re.compile(
    r"(?<!\w)(?:(?:https?://(?:dx\.)?doi\.org/|doi\s*:\s*)?10\.\d{4,9}/[^\s<>\x22?#]+|"
    r"(?:PMCID\s*:\s*)?PMC[1-9]\d{0,12}|PMID\s*:\s*[1-9]\d{0,11}|(?:ERIC\s*:\s*)?(?:ED|EJ)\d{6,8})(?!\w)",
    re.I,
)


def references_in(text):
    ids = []
    def remove(match):
        raw = match[0].rstrip(".,;:!?'»”")
        while raw.endswith(")") and raw.count(")") > raw.count("("):
            raw = raw[:-1]
        key = parse_id(raw)
        if not key:
            return match[0]
        if key not in ids:
            ids.append(key)
        return " "
    clean = _REFERENCE.sub(remove, text)
    clean = re.sub(r"\b(?:in (?:the|this) (?:article|paper|study)|в (?:статье|работе|исследовании))"
                   r"(?:\s+(?:with|с))?\s*(?:DOI|PMID|PMCID|ERIC)?\s*(?=[?.,!;:]|$)", " ", clean, flags=re.I)
    return ids, " ".join(clean.split()).strip(" ?.,;:!")


def compares_dois(ids, text):
    """Only take the two-record route when the user explicitly requests a comparison."""
    if len(ids) != 2 or not all(kind == "doi" for kind, _ in ids):
        return False
    if re.search(r"\b(?:arxiv\s*:\s*\d|NCT\d|PMID\s*\d)|"
                 r"\b(?:don['’]t|do not|не)\s+(?:compare|contrast|сравни\w*|сопостав\w*)", text, re.I):
        return False
    return bool(re.search(r"\b(?:compare|contrast|versus|vs\.?|comparison between|"
                          r"differences? between|сравни(?:ть|те)?|сопостав(?:ь|ьте|ить)|"
                          r"сравнение|сопоставление|различаются|отличаются)\b", text, re.I))
