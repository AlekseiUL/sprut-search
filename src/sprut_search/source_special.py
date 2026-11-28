"""ERIC education bibliography, using only the documented public metadata search."""

import re
from urllib.parse import urlencode

from .source_fields import _base, _doi, _doi_url, _text, _types, _year
from .source_http import BASE, SourceError, fetch_json


def eric_rows(query, limit):
    # Specify fields on the server so abstracts and full-text links are never requested.
    params = {"search": query, "start": 0, "rows": limit, "format": "json",
              "fields": "id,title,author,publicationdateyear,publicationtype,url"}
    data = fetch_json("eric", BASE["eric"] + "?" + urlencode(params))
    if data is None:
        raise SourceError("eric", "unavailable")
    try:
        docs = data["response"]["docs"]
        if not isinstance(docs, list):
            raise ValueError
        rows = []
        for doc in docs[:limit]:
            eric_id = doc.get("id", "")
            if not re.fullmatch(r"(?:ED|EJ)[0-9]{6,8}", eric_id) or not doc.get("title"):
                continue
            url = "https://eric.ed.gov/?id=" + eric_id
            doi = _doi(doc.get("url"))
            row = _base("eric", doc["title"], doi, _doi_url(doi) if doi else url, url)
            row.update(eric=eric_id, year=_year(doc.get("publicationdateyear")),
                       authors=[name for p in (doc.get("author") or []) if (name := _text(p, 160))])
            _types(row, doc.get("publicationtype") or [])
            rows.append(row)
        return rows
    except (KeyError, ValueError, AttributeError, TypeError):
        raise SourceError("eric", "invalid_response") from None
