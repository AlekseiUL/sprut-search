"""Read article-body passages only after checking the primary record and its license."""

import re
from collections import Counter
from xml.etree import ElementTree as ET

from .source_http import SourceError

_XLINK = "{http://www.w3.org/1999/xlink}href"
_CC = re.compile(
    r"https?://(?:www\.)?creativecommons\.org/(?:(licenses/by)/(1\.0|2\.0|2\.5|3\.0|4\.0)"
    r"|(publicdomain/zero)/(1\.0))/?\Z", re.I,
)
_INLINE = {
    "p", "bold", "italic", "sup", "sub", "underline", "sc", "monospace",
    "roman", "sans-serif", "strike", "overline", "named-content", "styled-content",
    "xref", "ext-link", "email", "break",
}
_GROUPS = {"body", "floats-group", "sec", "boxed-text", "list", "list-item"}
_SAFE_ID = re.compile(r"[A-Za-z_][A-Za-z0-9_.:-]{0,150}\Z")
_PROVIDER = "europe_pmc"


def _plain(node):
    if node is None:
        return ""
    text = "".join(node.itertext())
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]", "", text)
    return " ".join(text.split())


def _article_license(meta):
    grants = []
    for node in meta.findall("permissions/license"):
        # Permission to text-mine or permission for a particular version alone
        # does not license sending or redistributing passages from this record.
        if node.get("specific-use") or node.get("applies_to") or node.get("start_date"):
            raise SourceError(_PROVIDER, "rights_unknown")
        if (node.get("license-type") or "").lower() in {"text-mining", "textmining", "metadata"}:
            raise SourceError(_PROVIDER, "rights_unknown")
        value = node.get(_XLINK) or node.get("href") or ""
        match = _CC.fullmatch(value.strip())
        if not match:
            raise SourceError(_PROVIDER, "rights_unknown")
        path, version = (match[1], match[2]) if match[1] else (match[3], match[4])
        label = ("CC BY " if match[1] else "CC0 ") + version
        grants.append((label, f"https://creativecommons.org/{path.lower()}/{version}/"))
    if len(set(grants)) != 1:
        raise SourceError(_PROVIDER, "rights_unknown")
    return grants[0]


def _attribution(meta):
    title = _plain(meta.find("title-group/article-title"))
    contributors = []
    for person in meta.findall("contrib-group/contrib"):
        if person.get("contrib-type") != "author":
            continue
        name = person.find("name")
        if name is None:
            author = _plain(person.find("collab")) or _plain(person.find("string-name"))
        else:
            author = " ".join(filter(None, [_plain(name.find("given-names")), _plain(name.find("surname"))]))
        if author:
            contributors.append(author)
    authors = ", ".join(contributors[:3]) + (" et al." if len(contributors) > 3 else "")
    notice = _plain(meta.find("permissions/copyright-statement")) or _plain(meta.find("permissions/copyright-holder"))
    if not title or not (authors or notice):
        raise SourceError(_PROVIDER, "attribution_unavailable")
    return " · ".join(filter(None, (authors, title, notice)))


def _segments(text):
    """Emit a complete sentence or a complete short paragraph. Omit oversized sentences."""
    if len(text) <= 650:
        if len(text) >= 12:
            yield text, ""
        return
    for index, sentence in enumerate(re.split(r"(?<=[.!?])\s+(?=[A-ZА-ЯЁ“(])", text), 1):
        if 12 <= len(sentence) <= 650:
            yield sentence, f"/sentence[{index}]"


def _collect(root, pmcid):
    # Only traverse authored prose. Figures, captions, tables, quotations,
    # reference lists, nested articles and supplements are outside this scope.
    results = []
    url = "https://europepmc.org/articles/" + pmcid

    def walk(node, path, anchor, section, depth=0):
        if depth > 64 or len(results) >= 800:
            return
        notices = ("permissions", "attrib", "copyright-statement", "caption/attrib", "caption/permissions")
        if any(node.find(tag) is not None for tag in notices):
            return
        element_id = node.get("id", "")
        if _SAFE_ID.fullmatch(element_id):
            anchor, path = element_id, node.tag + "#" + element_id
        if node.tag == "p":
            if any(part.tag not in _INLINE for part in node.iter()):
                return
            for text, suffix in _segments(_plain(node)):
                results.append({
                    "text": text, "locator": path + suffix, "section": section,
                    "url": url + ("#" + anchor if anchor else ""),
                })
                if len(results) >= 800:
                    break
            return
        title = _plain(node.find("title")) or _plain(node.find("caption/title"))
        counts = Counter()
        for child in node:
            counts[child.tag] += 1
            if child.tag in _GROUPS or child.tag == "p":
                walk(child, f"{path}/{child.tag}[{counts[child.tag]}]", anchor, title[:300] or section, depth + 1)

    for name in ("body", "floats-group"):
        container = root.find(name)
        if container is not None:
            walk(container, name, "", "")
    return results


def parse_passages(raw, pmcid, expected_doi=None):
    # OA JATS often contains a conventional external DOCTYPE. ElementTree does
    # not resolve external DTDs. Internal entity declarations are unnecessary.
    if len(raw) > 5_000_000 or b"\0" in raw or b"<!ENTITY" in raw or re.search(br"<!DOCTYPE[^>]*\[", raw):
        raise SourceError(_PROVIDER, "invalid_xml")
    try:
        root = ET.fromstring(raw)
    except (ET.ParseError, ValueError, RecursionError, LookupError):
        raise SourceError(_PROVIDER, "invalid_xml") from None
    if root.tag.rsplit("}", 1)[-1] != "article":
        raise SourceError(_PROVIDER, "invalid_xml")
    # Strip only the common article namespace; keep foreign subtrees distinct.
    if root.tag.startswith("{"):
        common = root.tag.partition("}")[0] + "}"
        for node in root.iter():
            if node.tag.startswith(common):
                node.tag = node.tag[len(common):]
    meta = root.find("front/article-meta")
    if meta is None:
        raise SourceError(_PROVIDER, "identity_mismatch")
    ids = {n.get("pub-id-type"): (n.text or "").strip() for n in meta.findall("article-id")}
    article_pmc = (ids.get("pmcid") or ids.get("pmc") or "").upper()
    if article_pmc.isdigit():
        article_pmc = "PMC" + article_pmc
    if article_pmc != pmcid or (expected_doi and ids.get("doi", "").lower() != expected_doi.lower()):
        raise SourceError(_PROVIDER, "identity_mismatch")
    article_type = (root.get("article-type") or "").lower()
    title = _plain(meta.find("title-group/article-title")).lower()
    notices = {"retracted-article", "retraction-forward", "partial-retraction", "corrected-article",
               "correction-forward", "concerning-article", "expression-of-concern"}
    if (article_type in {"retraction", "partial-retraction", "correction", "expression-of-concern", "withdrawal"}
            or title.startswith(("retracted:", "[retracted]", "withdrawn:", "[withdrawn]"))
            or any(link.get("related-article-type") in notices for link in meta.findall("related-article"))):
        raise SourceError(_PROVIDER, "editorial_notice")
    license_label, license_url = _article_license(meta)
    attribution = _attribution(meta)
    passages = _collect(root, pmcid)
    for p in passages:
        p.update(license=license_label, license_url=license_url, attribution=attribution, pmcid=pmcid)
    return passages
