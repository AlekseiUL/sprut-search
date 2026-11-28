"""Read unambiguous cells of author-provided JATS tables with their original labels."""

from collections import Counter
import re


def _label_key(value):
    return " ".join(value.casefold().split()).rstrip(".")


def _grid(rows, render):
    """Expand explicit JATS spans to visual coordinates. Reject collisions and holes."""
    if not 1 <= len(rows) <= 300:
        return []
    grid = [{} for _ in rows]
    for r, row in enumerate(rows):
        c = 0
        for field in row:
            if field.tag not in {"td", "th"} or field.get("headers"):
                return []
            while c in grid[r]:
                c += 1
            height, width = field.get("rowspan", "1"), field.get("colspan", "1")
            if not re.fullmatch(r"[1-9]\d{0,2}", height) or not re.fullmatch(r"[1-9]\d?", width):
                return []
            h, w = int(height), int(width)
            if r + h > len(rows) or c + w > 32:
                return []
            value = render(field)
            for rr in range(r, r + h):
                for cc in range(c, c + w):
                    if cc in grid[rr]:
                        return []
                    grid[rr][cc] = (value, r, c, w, h)
            c += w
    columns = set(grid[0])
    if not columns or any(set(row) != columns for row in grid):
        return []
    return [[row[c] for c in range(len(columns))] for row in grid]


def cells(wrap, render):
    if any(n.tag in {"permissions", "attrib", "copyright-statement", "license", "license-ref", "source", "xref"}
           or n.get("specific-use") for n in wrap.iter()):
        return
    tables = list(wrap.iter("table"))
    if len(tables) != 1 or tables[0] not in (wrap.find("table"), wrap.find("alternatives/table")):
        return
    table = tables[0]
    caption = wrap.find("caption")
    if caption is None:
        return
    parts = [render(n) for n in caption if n.tag in {"title", "p"}]
    if not parts or not all(parts) or len(parts) != len(caption):
        return
    caption_text = " ".join(parts)
    foot = wrap.find("table-wrap-foot")
    note = ""
    if foot is not None:
        # Preserve a single table-wide contextual note in full. Multiple footnotes,
        # cell-specific marks and references need an explicit association.
        if len(foot) != 1 or foot[0].tag != "fn" or len(foot[0]) != 1 or foot[0][0].tag != "p":
            return
        note = render(foot[0][0])
        if not note or len(note) > 650:
            return
    if re.search(r"\b(?:adapted|reproduced|reprinted|modified|translated|taken|borrowed) from\b|"
                 r"\b(?:source|credit|copyright|permission|courtesy)\b|\b(?:data|values) (?:taken )?from\b|©|third.party", caption_text + " " + note, re.I):
        return
    label = render(wrap.find("label"))
    if not label or len(caption_text) > 450 or len(table.findall("tbody")) != 1 or table.find("tfoot") is not None:
        return
    head = _grid(table.findall("thead/tr"), render)
    body = _grid(table.findall("tbody/tr"), render)
    if not head or not body or not 2 <= len(head[0]) == len(body[0]) <= 32:
        return
    titles = []
    for column in zip(*head):
        fields = []
        previous = None
        for text, r, c, _, _ in column:
            if (r, c) != previous:
                fields.append(text)
                previous = (r, c)
        titles.append(" / ".join(filter(None, fields)))
    axes = 1
    first_labels = Counter(_label_key(row[0][0]) for row in body)
    if len(first_labels) < len(body):
        if (len(titles) < 3 or not re.search(r"\b(?:site|group|measure|species|location|treatment|station|"
                                            r"category|variable|time|season)\b|^(?:city|cities|city\(ies\))$",
                                            titles[1], re.I)):
            return
        axes = 2
    if not all(titles[axes:]) or len({t.casefold() for t in titles[axes:]}) != len(titles) - axes:
        return
    names = [" / ".join(x[0] for x in row[:axes]) for row in body]
    if len({name.casefold() for name in names}) != len(body):
        return
    for r, (name, row) in enumerate(zip(names, body), 1):
        if any(not cell[0] or cell[3] != 1 for cell in row[:axes]):
            continue
        for c, (title, (value, _, _, w, h)) in enumerate(zip(titles[axes:], row[axes:]), axes + 1):
            if not value or value in {"–", "—", "-", "..."} or w != 1 or h != 1:
                continue
            context = dict(label=label, caption=caption_text, row=name, column=title, value=value)
            text = " | ".join(context.values())
            context["row_headers"] = titles[:axes]
            # Evaluate uniqueness in the complete grid, including cells later withheld or truncated.
            if axes == 2 and first_labels[_label_key(row[0][0])] == 1:
                context["unique_first_label"] = row[0][0]
            if note:
                context["note"] = note
            if len(text) <= 650:
                yield dict(kind="table_cell", table=context, text=text), f"/tbody/tr[{r}]/cell[{c}]"


def select_cell(passages, row, column, label=None):
    wanted_row = _label_key(row)
    wanted_column = _label_key(column)
    return [p for p in passages if p.get("kind") == "table_cell"
            and wanted_row and wanted_row in (_label_key(p["table"]["row"]),
                                               _label_key(p["table"].get("unique_first_label", "")))
            and _label_key(p["table"]["column"]) == wanted_column
            and (not label or _label_key(p["table"]["label"]) == _label_key(label))]


def headings(passages):
    output = {}
    for p in passages:
        if p.get("kind") != "table_cell":
            continue
        cell = p["table"]
        key = p["locator"].partition("/tbody/")[0]
        if key not in output:
            if len(output) >= 8:
                continue
            output[key] = dict(label=cell["label"], caption=cell["caption"], locator=key, url=p["url"],
                               license_url=p["license_url"], attribution=p["attribution"],
                               rows=[], columns=[])
        for name, limit in (("row", 10), ("column", 32)):
            labels = output[key][name + "s"]
            if cell[name] not in labels and len(labels) < limit:
                labels.append(cell[name])
    return list(output.values())
