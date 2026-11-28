"""Read article-body passages only after checking the primary record and its license."""

import re
import unicodedata
from collections import Counter
from xml.etree import ElementTree as ET

from .source_http import SourceError
from . import article_tables

_XLINK = "{http://www.w3.org/1999/xlink}href"
_CC = re.compile(
    r"https?://(?:www\.)?creativecommons\.org/(?:(licenses/by)/(1\.0|2\.0|2\.5|3\.0|4\.0)"
    r"|(publicdomain/zero)/(1\.0))/?\Z", re.I,
)
_INLINE = {
    "p", "bold", "italic", "sup", "sub", "underline", "sc", "monospace",
    "roman", "sans-serif", "named-content", "styled-content",
    "xref", "ext-link", "email", "break",
}
_GROUPS = {"body", "floats-group", "sec", "boxed-text", "list", "list-item"}
_SAFE_ID = re.compile(r"[A-Za-z_][A-Za-z0-9_.:-]{0,150}\Z")
_PROVIDER = "europe_pmc"


def _clean(text):
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]", "", text)
    return " ".join(text.split())


def _plain(node):
    if node is None:
        return ""
    if node.tag in {"title", "article-title"}:
        return _clean(_inline_text(node) or "")
    return _clean("".join(node.itertext()))


def _inline_text(node, depth=0):
    """Keep scientific notation explicit; skip paragraphs with unsupported markup."""
    title = depth == 0 and node.tag in {"title", "article-title", "label", "th", "td"}
    if depth > 64 or (not title and node.tag not in _INLINE):
        return None
    if node.tag == "break":
        return " "
    pieces = [node.text or ""]
    for child in node:
        rendered = _inline_text(child, depth + 1)
        if rendered is None:
            return None
        tail = child.tail or ""
        # Some deposits pretty-print an italic SI prefix on its own line.
        # Keep the printed unit intact only next to a number and a unit token.
        if (child.tag == "italic" and rendered in {"μ", "µ"} and re.search(r"\d\s*$", pieces[-1])
                and re.match(r"\s*\n\s*(?:as|cd|m|g|s|l|L|mol|Hz|Pa|A|V|W)(?=\s*(?:[,.;:()/%]|$))", tail)):
            tail = tail.lstrip()
        pieces.extend((rendered, tail))
    content = "".join(pieces)
    if node.tag == "xref":
        return f"[ref: {_clean(content)}]" if content.strip() else "[ref]"
    if node.tag in {"sup", "sub"}:
        if node.find(".//xref") is not None:
            # Bibliographic footnotes are frequently themselves superscripted.
            if re.fullmatch(r"(?:\[ref(?:: [^\[\]]+)?\]|[\s,;–—-])+", content):
                return content
            return None
        token = content.strip()
        # A single mathematical glyph, e.g. the solar symbol in M subscript ⊙,
        # is an atomic index. Keep it verbatim inside the explicit grouping.
        if not (re.fullmatch(r"[\w+−.\-]+", token) or
                (len(token) == 1 and unicodedata.category(token) == "Sm")):
            return None
        # A following digit or variable cannot become part of this exponent/index.
        marker = "^" if node.tag == "sup" else "_"
        return f"{marker}({content.strip()})"
    return content


def _grant(url):
    match = _CC.fullmatch((url or "").strip())
    if not match:
        raise SourceError(_PROVIDER, "rights_unknown")
    path, version = (match[1], match[2]) if match[1] else (match[3], match[4])
    label = ("CC BY " if match[1] else "CC0 ") + version
    return label, f"https://creativecommons.org/{path.lower()}/{version}/"


def _grants_at(node):
    return {_grant(node.attrib[key]) for key in (_XLINK, "href") if key in node.attrib}


def _check_link_label(link, grant, *, required):
    description = _plain(link).casefold()
    # A parent href already identifies the grant when the anchor only says
    # "here". An anchor explicitly naming a license must agree with that href.
    if not required and not re.search(
        r"creativecommons\.org|creative commons (?:zero|\d)|\bcc(?:[ -]*by|0)\b|public domain|"
        r"\battribution\b|non[ -]?commercial|no[ -]?derivatives|share[ -]?alike", description
    ):
        return
    label, url = grant
    description = description.removesuffix(f"({label.casefold()})").rstrip()
    version = re.escape(label.split()[-1])
    names = (r"(?:(?:creative commons )?attribution|cc[ -]by)" if label.startswith("CC BY")
             else r"(?:creative commons (?:zero|cc0)|cc0|public domain dedication)")
    if re.fullmatch(names + rf"(?: {version})?(?: international| universal)?(?: license| public domain dedication)?",
                    description):
        return
    if not description.startswith(("http://", "https://")) or _grant(description) != (label, url):
        raise SourceError(_PROVIDER, "rights_unknown")


def _paragraph_grant(node):
    """Accept a bare grant or a recognized article-level statement around one link."""
    if len(node) != 1 or node[0].tag != "license-p" or (node.text or "").strip():
        raise SourceError(_PROVIDER, "rights_unknown")
    paragraph = node[0]
    if len(paragraph) != 1 or paragraph[0].tag != "ext-link" or (paragraph.tail or "").strip():
        raise SourceError(_PROVIDER, "rights_unknown")
    link = paragraph[0]
    if any(e.get(attr) for e in (paragraph, link) for attr in ("specific-use", "applies_to", "start_date")):
        raise SourceError(_PROVIDER, "rights_unknown")
    grants = _grants_at(link)
    if len(grants) != 1 or len(link):
        raise SourceError(_PROVIDER, "rights_unknown")
    prefix = _clean(paragraph.text or "").lower()
    suffix = _clean(link.tail or "").lower()
    if prefix and not re.fullmatch(
        r"(?:(?:this is an open[ -]access article distributed|(?:this (?:article|work) is )?"
        r"(?:licensed|distributed|(?:made )?available)) under(?: the terms of)?(?: the| a)?|licen[cs]e:)", prefix
    ):
        raise SourceError(_PROVIDER, "rights_unknown")
    if suffix not in ("", ".", ", which permits unrestricted use, distribution, and reproduction in any medium, "
                      "provided the original author and source are credited."):
        raise SourceError(_PROVIDER, "rights_unknown")
    _check_link_label(link, next(iter(grants)), required=True)
    return grants


def _article_license(meta):
    grants = set()
    for node in meta.findall("permissions/license"):
        # Permission to text-mine or permission for a particular version alone
        # does not license sending or redistributing passages from this record.
        if node.get("specific-use") or node.get("applies_to") or node.get("start_date"):
            raise SourceError(_PROVIDER, "rights_unknown")
        kind = (node.get("license-type") or "").lower()
        if kind in {"text-mining", "textmining", "metadata", "restricted", "proprietary", "all rights reserved"} or re.search(
                r"non[ -]?commercial|no[ -]?derivatives|share[ -]?alike|\b(?:nc|nd|sa)\b", kind):
            raise SourceError(_PROVIDER, "rights_unknown")
        direct = _grants_at(node)
        if direct:
            grants.update(direct)
            for paragraph in node.findall("license-p"):
                before = paragraph.text or ""
                for child in paragraph:
                    # A license paragraph may also point to a separate metadata
                    # repository. The location of data is not a license for prose.
                    data_link = re.search(r"\b(?:data|metadata)\b[^.!?]{0,100}\b(?:available|deposited) at\s*$",
                                          before, re.I)
                    if child.tag == "ext-link":
                        href = child.get(_XLINK) or child.get("href") or ""
                        if not data_link or "creativecommons.org/" in href.casefold():
                            linked = _grants_at(child)
                            for grant in linked or direct:
                                _check_link_label(child, grant, required=False)
                            grants.update(linked)
                    before = child.tail or ""
        else:
            grants.update(_paragraph_grant(node))
    if len(grants) != 1:
        raise SourceError(_PROVIDER, "rights_unknown")
    return next(iter(grants))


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


_REVIEW_CONTEXT = re.compile(
    r"\b(?:preliminary (?:result|estimate|finding)|(?:previous|prior|earlier) "
    r"(?:stud(?:y|ies)|work|reports?|research|surveys?|estimate)|contrary to|did not hold|"
    r"(?:was|were) (?:false|incorrect|misleading)|not (?:supported|confirmed|replicated|reproduced)|"
    r"our (?:results|findings) were inconclusive|after (?:correction|adjustment)|"
    r"предыдущ\w* исследован\w*|не подтвердил\w*)\b", re.I)
_QUALIFYING_NEXT = re.compile(r"^(?:however|but|except|only|nevertheless|однако|но|только)\b", re.I)


def needs_context_review(paragraph, text):
    """Skip automatic inference when the paragraph attributes or qualifies an observation."""
    if _REVIEW_CONTEXT.search(paragraph):
        return True
    if paragraph != text:
        # A repeated sentence may have different qualifiers at each occurrence.
        following = paragraph.split(text)[1:]
        return any(_QUALIFYING_NEXT.match(tail.lstrip()) for tail in following)
    return False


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
    # Keep prose and explicitly labelled table cells separate. Never follow references.
    results = []
    table_results = []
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
        if node.tag == "table-wrap":
            if len(table_results) >= 800:
                return
            def render(n):
                if n is None or (n.tag in {"td", "th"} and len(n.findall("p")) > 1):
                    return ""
                return _clean(_inline_text(n) or "")
            for item, suffix in article_tables.cells(node, render):
                location = section + " " + item["table"]["caption"]
                if re.search(r"\b(methods?|procedures?|protocols?|materials|experimental setup)\b", location, re.I):
                    continue
                if re.search(r"\b[ACGTUNacgtun]{16,}\b", item["text"] + " " + item["table"].get("note", "")):
                    continue
                table_results.append(dict(item, locator=path + suffix, section=section,
                                          url=url + ("#" + anchor if anchor else "")))
                if len(table_results) >= 800:
                    break
            return
        if node.tag == "p":
            text = _inline_text(node)
            if text is None:
                return
            paragraph = _clean(text)
            for text, suffix in _segments(paragraph):
                results.append({
                    "text": text, "locator": path + suffix, "section": section,
                    "url": url + ("#" + anchor if anchor else ""),
                })
                if needs_context_review(paragraph, text):
                    results[-1]["requires_context_review"] = True
                if len(results) >= 800:
                    break
            return
        title = _plain(node.find("title")) or _plain(node.find("caption/title"))
        counts = Counter()
        for child in node:
            counts[child.tag] += 1
            if child.tag in _GROUPS or child.tag in {"p", "table-wrap"}:
                walk(child, f"{path}/{child.tag}[{counts[child.tag]}]", anchor, title[:300] or section, depth + 1)

    for name in ("body", "floats-group"):
        container = root.find(name)
        if container is not None:
            walk(container, name, "", "")
    return results + table_results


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
    identifiers = meta.findall("article-id")
    for kinds in ({"doi"}, {"pmc", "pmcid"}):
        values = {(n.text or "").strip().casefold() for n in identifiers if n.get("pub-id-type") in kinds}
        if "pmc" in kinds:
            values = {v.removeprefix("pmc") for v in values}
        if len(values) > 1:
            raise SourceError(_PROVIDER, "identity_mismatch")
    ids = {n.get("pub-id-type"): (n.text or "").strip() for n in identifiers}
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
