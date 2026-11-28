"""Generate the operation table from the installed registry. No network calls."""
from collections import Counter
from pathlib import Path

from sprut_search.catalog import PRIORITY, entries, status
from sprut_search.query_guidance import for_operation

ROOT = Path(__file__).resolve().parents[2]


def clean(value):
    return str(value or "").replace("|", "&#124;").replace("\n", " ")


def link(label, value):
    path = str(value or "").split("#", 1)[0] if str(value or "").startswith("docs/") else str(value or "")
    if path.startswith("docs/"):
        path = path.removeprefix("docs/")
    return f"[{label}]({path})" if path else ""


def table():
    sources = entries()
    operations = [op for src in sources.values() for op in src["operations"].values()]
    counts = Counter(status(src) for src in sources.values())
    states = Counter(op["status"] for op in operations)
    lines = [
        "# Scientific source coverage", "",
        f"{len(sources)} unique sources and {len(operations)} operations. The initial catalog contained four sources. "
        "Zenodo's REST and OAI-PMH interfaces share one source ID. Bioregistry is an additional external directory. "
        "Its bibliography is attributed to that directory. A release lookup reports the kind of object and version supplied by its publisher.", "",
        "| State | Sources | Operations |", "|---|---:|---:|",
        *[f"| `{s}` | {counts[s]} | {states[s]} |" for s in PRIORITY], "",
        "A verified source has at least one operation that returned a record in a live check. "
        "Each row below gives the status of the individual operation. "
        "With `implemented_unverified` the adapter exists and the live requirement is outstanding. "
        "Manual and blocked operations send zero HTTP requests.", "",
        "Use `sprut-search sources --source SOURCE --format json` for the owner, aliases, fields, attribution, "
        "conditions, limits, examples and verification date, or `sprut-search sources --details --format json` for the complete registry. "
        "Run an operation with `sprut-search catalog SOURCE OPERATION 'INPUT' --limit 1 --format json`. "
        "Agents use the same arguments with the MCP tool `catalog`. Full-text citations have a locator and licence. "
        "Structured observations have units when supplied and keep the source and time period.", "",
        "Choose a task with `sprut-search sources --intent statistics` or consult the [bilingual query guide](query-guide.md).", "",
        "| Source and aliases | Operation and example | When to use it and how to ask | Status and evidence |",
        "|---|---|---|---|"]
    for key, entry in sorted(sources.items()):
        aliases = ", ".join(str(a) for a in entry["aliases"] if a != entry["name"])
        title = clean(entry["name"]) + f" (`{key}`)" + (" · " + clean(aliases) if aliases else "")
        for op_name, op in entry["operations"].items():
            proof = link("check", op.get("evidence")) if op.get("evidence") else ""
            links = " · ".join(s for s in [link("API", op.get("docs_url") or entry["docs_url"]),
                                      link("terms", op.get("terms_url") or entry["terms_url"]), proof] if s)
            note = clean(op["note"]) if not op["status"].startswith("verified") else ""
            guide = for_operation(key, op_name, op)
            lines.append(f"| {title} | `{clean(op_name)}` · `{clean(op['example'])}` | "
                         f"{clean(guide['when'])} {clean(guide['how'])} | `{op['status']}` {note} {links} |")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    (ROOT / "docs" / "coverage.md").write_text(table(), encoding="utf-8")
