"""Exact public series, catalogue records and earthquake observations."""
import json
import math
import os
import re
import unicodedata
from datetime import date, datetime, timedelta, timezone
from urllib.parse import quote, urlencode

from . import world_bank
from .research_terms import romanized
from .source_http import SourceError


BASES = {
    "world_bank": ["https://api.worldbank.org/v2"],
    "us_treasury": ["https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v1/accounting/od/rates_of_exchange"],
    "usgs": ["https://earthquake.usgs.gov/fdsnws/event/1/query"],
    "openml": ["https://www.openml.org/api/v1/json/data"],
    "gbif": ["https://api.gbif.org/v1/species/match"],
    "noaa_cdo": ["https://www.ncei.noaa.gov/cdo-web/api/v2/datasets"],
    "fred": ["https://api.stlouisfed.org/fred/series"],
    "data_commons": ["https://api.datacommons.org/v2/observation"],
}
FRED_NOTICE = "This product uses the FRED® API but is not endorsed or certified by the Federal Reserve Bank of St. Louis."


def operation(example, material, identifiers, fields, reuse, *, credential=None):
    return dict(status="implemented_unverified", material=material, identifiers=identifiers,
                fields=fields.split(), reuse=reuse, access=credential or "anonymous",
                limit="One GET and at most 10 records per call.", checked_at=None, evidence=None,
                example=example, note=("Set " + credential + " locally for a permitted free account."
                                       if credential else "Run the installed catalog command to verify this operation."))


def source(name, owner, docs, terms, aliases, **operations):
    return dict(name=name, owner=owner, docs_url=docs, terms_url=terms, aliases=aliases, operations=operations)


ENTRIES = {
    "world_bank": source("World Bank Indicators", "World Bank",
        "https://datahelpdesk.worldbank.org/knowledgebase/articles/889392-about-the-indicators-api-documentation",
        "https://www.worldbank.org/en/about/legal/terms-of-use-for-datasets", ["World Bank", "Всемирный банк"],
        observation=operation("GEO/SP.POP.TOTL/2020", "Country/period observation in a named indicator series",
            "Country name (English or Russian) or ISO3, followed by /indicator/year", "id title value unit period url", "Attribute the indicator and World Bank; consult series-specific rights.")),
    "us_treasury": source("US Treasury Fiscal Data", "US Treasury Fiscal Service",
        "https://fiscaldata.treasury.gov/api-documentation/", "https://fiscaldata.treasury.gov/api-documentation/",
        ["Fiscal Data", "US Treasury"],
        observation=operation("2020-12-31", "Treasury reporting exchange rates on a stated date", "YYYY-MM-DD",
            "id title value unit period url", "Public fiscal data; attribute Treasury and retain the reporting date.")),
    "usgs": source("USGS Earthquake Catalog", "US Geological Survey",
        "https://earthquake.usgs.gov/fdsnws/event/1/", "https://www.usgs.gov/information-policies-and-instructions/copyrights-and-credits",
        ["ComCat", "USGS"],
        resolve=operation("official20110311054624120_30", "Earthquake event, UTC origin time and magnitude", "ComCat event ID",
            "id title value unit period url", "Attribute USGS ComCat and the event author; magnitude may be revised."),
        search=operation("2011-03-11/8", "Earthquakes on a UTC day by magnitude or place", "YYYY-MM-DD/minimum magnitude or YYYY-MM-DD/place:name",
            "id title value unit period url", "Attribute the event page. No station or individual-location data.")),
    "openml": source("OpenML", "OpenML Foundation", "https://www.openml.org/apis",
        "https://www.openml.org/terms", ["OpenML datasets"],
        resolve=operation("61", "Versioned dataset metadata and declared target attribute", "OpenML dataset ID",
              "id title version url source_url default_target_attribute field_urls",
              "Registry facts only. Check upstream dataset rights independently."),
        search_name=operation("iris", "Dataset versions under an exact name", "OpenML dataset name",
              "id title version url source_url number_of_instances field_urls", "Registry facts only. File content and access are outside this operation.")),
    "gbif": source("GBIF Species API", "Global Biodiversity Information Facility",
        "https://techdocs.gbif.org/en/openapi/", "https://www.gbif.org/terms", ["GBIF"],
        match=operation("Quercus robur", "Exact scientific-name match in the taxonomic backbone", "scientific name",
              "id title url", "Attribute the GBIF taxonomy. No occurrence records or coordinates.")),
    "noaa_cdo": source("NOAA Climate Data Online", "NOAA NCEI",
        "https://www.ncei.noaa.gov/cdo-web/webservices/v2", "https://www.noaa.gov/disclaimer", ["NCDC", "NOAA CDO"],
        resolve=operation("GHCND", "Climate dataset coverage metadata", "NOAA dataset ID",
              "id title period url", "NOAA catalogue metadata; credit NCEI and check the data producer.",
              credential="SPRUT_NOAA_CDO_KEY")),
    "fred": source("FRED", "Federal Reserve Bank of St. Louis", "https://fred.stlouisfed.org/docs/api/fred/series.html",
        "https://fred.stlouisfed.org/docs/api/terms_of_use.html", ["Federal Reserve Economic Data"],
        resolve=operation("UNRATE", "Economic series identity, frequency and units", "FRED series ID",
              "id title unit url attribution", FRED_NOTICE + " Rights vary by series.", credential="SPRUT_FRED_KEY")),
    "data_commons": source("Data Commons", "Data Commons", "https://docs.datacommons.org/api/rest/v2/observation.html",
        "https://datacommons.org/about", ["DataCommons"],
        observation=operation("country/JPN Count_Person 2019", "Statistical observation and its original import facet",
              "entity DCID, variable DCID, year", "id title value unit period url attribution locator",
              "Retain import source and facet. Each original dataset has its own terms.", credential="SPRUT_DATA_COMMONS_KEY")),
}


# Operation-specific smoke tests from the installed distribution.
_VERIFIED = {"world_bank": {"observation"}, "us_treasury": {"observation"},
             "usgs": {"search", "resolve"}, "openml": {"search_name", "resolve"}, "gbif": {"match"}}
for name, entry in ENTRIES.items():
    for method_name, op in entry["operations"].items():
        op.update(checked_at="2026-11-28", evidence=f"docs/checks/statistics.json#{name}.{method_name}")
        if method_name in _VERIFIED.get(name, set()):
            op.update(status="verified_default", note="The installed CLI returned a primary record for the example.")
ENTRIES["world_bank"]["operations"]["observation"]["limit"] = "One observation; named countries may require one additional country-index request."


def checked(value, pattern, label):
    if not re.fullmatch(pattern, value, re.ASCII):
        raise ValueError(label)
    return value


def document(raw):
    if raw is None:
        return None
    return json.loads(raw)


def api(source, params, tail=""):
    return BASES[source][0] + tail + ("?" + urlencode(params, doseq=True) if params else "")


_COUNTRIES = {"чили": "chile", "японии": "japan", "япония": "japan", "турции": "turkey",
              "индонезии": "indonesia", "непале": "nepal", "мексике": "mexico",
              "китае": "china", "сша": "usa", "италии": "italy"}
_DAY_LIMIT = 1500


def _place_words(text):
    words = re.findall(r"[^\W\d_]+", unicodedata.normalize("NFC", text.casefold()))
    folded = set()
    for word in words:
        word = romanized(_COUNTRIES.get(word, word))
        if word not in ("the", "of", "in"):
            folded.add(word)
    return folded


def country_code(text, get):
    if re.fullmatch("[A-Za-z]{3}", text):
        return text.upper()
    # Resolve a country against the provider's own catalogue without sending the
    # question to that endpoint. Reject competing names rather than picking one.
    raw = document(get(api("world_bank", {"format": "json", "per_page": 350}, "/country")))
    if not raw or len(raw) != 2 or not isinstance(raw[1], list):
        raise SourceError("world_bank", "country_catalog_unavailable")
    matches = world_bank.country_ids(text, raw[1])
    if len(matches) != 1:
        raise SourceError("world_bank", "specify_one_ISO3_country")
    return checked(matches.pop(), r"[A-Z]{3}", "country ISO3")


def execute(source, operation, value, limit, get):
    if source == "world_bank":
        location, code, year = value.rsplit("/", 2)
        code = checked(code.upper(), r"[A-Z0-9._-]{1,100}", "indicator")
        checked(year, r"[12][0-9]{3}", "year")
        iso = country_code(location, get)
        uri = api(source, {"format": "json", "date": year}, f"/country/{iso}/indicator/{code}")
        data = document(get(uri))
        if data is None:
            return []
        if not isinstance(data, list) or not data or "message" in data[0]:
            raise SourceError(source, "invalid_response")
        results = []
        for row in data[1] or []:
            if (row["indicator"]["id"], row["countryiso3code"], row["date"]) != (code, iso, year) or row["value"] is None:
                continue
            results.append(dict(id=f"{iso}/{code}/{year}", title=f"{row['indicator']['value']} — {row['country']['value']}",
                                kind="observation", url=uri, value=row["value"], period=year,
                                unit=row.get("unit") or ("people" if code == "SP.POP.TOTL" else "see series definition")))
        return results
    if source == "us_treasury":
        day = None if value == "latest" else date.fromisoformat(checked(value, r"\d{4}-\d{2}-\d{2}", "YYYY-MM-DD")).isoformat()
        params = {"fields": "record_date,country_currency_desc,exchange_rate",
                  "sort": "-record_date,country_currency_desc", "page[size]": limit}
        if day:
            params["filter"] = "record_date:eq:" + day
        uri = api(source, params)
        data = document(get(uri))
        return [] if data is None else [
            dict(id=row["record_date"] + "/" + row["country_currency_desc"], title=row["country_currency_desc"], kind="observation",
                 value=row["exchange_rate"], unit="units of the named currency per US dollar", period=row["record_date"], url=uri)
            for row in data["data"] if (not day or row["record_date"] == day) and row.get("exchange_rate") not in ("null", None)]
    if source == "usgs":
        params = {"format": "geojson"}
        location = None
        if operation == "resolve":
            params["eventid"] = checked(value, r"[A-Za-z0-9_-]{3,65}", "ComCat event ID")
        else:
            day, threshold = value.split("/")
            day = date.fromisoformat(day)
            params.update(starttime=day.isoformat(), endtime=(day + timedelta(days=1)).isoformat(),
                          limit=limit, orderby="time-asc")
            if threshold.startswith("place:"):
                name = threshold[6:]
                if not re.fullmatch(r"[^\W\d_][\w ,.'’-]{1,119}", name):
                    raise ValueError("USGS place name")
                location = _place_words(name)
                if not location:
                    raise ValueError("USGS place name")
                params.update(limit=_DAY_LIMIT + 1, eventtype="earthquake")
            else:
                magnitude = float(threshold)
                if not math.isfinite(magnitude) or not -2 <= magnitude <= 10:
                    raise ValueError("minimum magnitude")
                params["minmagnitude"] = magnitude
        data = document(get(api(source, params)))
        if data is None:
            return []
        rows = [data] if operation == "resolve" else data["features"]
        clarify = ("Уточните ID события USGS или название ближайшего населённого пункта."
                   if re.search("[а-яё]", value, re.I)
                   else "Which USGS event ID or more specific place should I use?")
        if location and len(rows) > _DAY_LIMIT:
            raise world_bank.Clarification(clarify)
        results = []
        for row in rows:
            props = row["properties"]
            if operation == "resolve" and value not in [row["id"], *(props.get("ids") or "").strip(",").split(",")]:
                continue
            when = datetime.fromtimestamp(props["time"]/1000, timezone.utc)
            if operation == "search" and when.date() != day:
                continue
            if location and not location <= _place_words(props.get("place") or props["title"]):
                continue
            results.append(dict(id=row["id"], title=props["title"], url=props["url"], kind="event",
                                value=props["mag"], unit=props.get("magType") or "magnitude", period=when.isoformat()))
        if location and len(results) > 1:
            raise world_bank.Clarification(clarify)
        return results
    if source == "openml":
        if operation == "resolve":
            checked(value, r"[1-9]\d{0,11}", "OpenML numeric ID")
            uri = api(source, {}, "/" + value)
            data = document(get(uri))
            rows = [] if data is None else [data["data_set_description"]]
        else:
            checked(value, r"[\w .-]{1,120}", "OpenML dataset name")
            uri = api(source, {}, "/list/data_name/" + quote(value, safe="") + f"/limit/{limit}")
            data = document(get(uri))
            rows = [] if data is None else data["data"]["dataset"]
        results = []
        for row in rows:
            ident = str(row["id"] if operation == "resolve" else row["did"])
            if (operation == "resolve" and ident != value) or (operation != "resolve" and row["name"].casefold() != value.casefold()):
                continue
            checked(ident, r"[1-9]\d{0,11}", "OpenML numeric ID")
            detail_url = api(source, {}, "/" + ident)
            record = dict(id=ident, title=row["name"], version=str(row["version"]),
                          url="https://www.openml.org/d/" + ident, source_url=uri, kind="dataset",
                          field_urls={"default_target_attribute": detail_url,
                                      "number_of_instances": api(source, {}, "/qualities/" + ident)})
            if operation == "resolve":
                target = row.get("default_target_attribute")
                if isinstance(target, str) and target.strip():
                    record["default_target_attribute"] = target
            else:
                for quality in row.get("quality") or []:
                    if quality.get("name") == "NumberOfInstances":
                        count = str(quality.get("value"))
                        if re.fullmatch(r"[0-9]{1,20}(?:\.0+)?", count):
                            record["number_of_instances"] = int(count.partition(".")[0])
                        break
            results.append(record)
        return results
    if source == "gbif":
        checked(value, r"[A-Za-z][A-Za-z .()-]{1,130}", "scientific name")
        data = document(get(api(source, {"name": value, "strict": "true"})))
        if not data or data["matchType"] != "EXACT":
            return []
        return [dict(id=str(data["usageKey"]), title=data["scientificName"], kind="taxon",
                     url="https://www.gbif.org/species/" + str(data["usageKey"]))]
    return credentialed(source, value, limit, get)


def credentialed(source, value, limit, get):
    op = next(iter(ENTRIES[source]["operations"].values()))
    key = os.getenv(op["access"])
    if not key:
        raise SourceError(source, "credential_required")
    if source == "noaa_cdo":
        code = checked(value.upper(), r"[A-Z0-9_-]{1,32}", "NOAA dataset ID")
        row = document(get(api(source, {}, "/" + code), headers={"token": key}))
        if row is None or row["id"] != code:
            return []
        return [dict(id=code, title=row["name"], kind="dataset", period=f"{row['mindate']}/{row['maxdate']}",
                     url="https://www.ncei.noaa.gov/cdo-web/datasets/" + code)]
    if source == "fred":
        code = checked(value.upper(), r"[A-Z0-9_]{1,60}", "FRED series ID")
        data = document(get(api(source, {"series_id": code, "api_key": key, "file_type": "json"})))
        return [] if data is None else [
            dict(id=code, title=row["title"], kind="series", unit=row["units"],
                 url="https://fred.stlouisfed.org/series/" + code, attribution=FRED_NOTICE)
            for row in data["seriess"] if row["id"] == code]
    entity, variable, year = checked(value, r"[A-Za-z0-9_/-]{1,90} [A-Za-z0-9_]{1,100} \d{4}", "entity variable year").split()
    params = {"date": year, "variable.dcids": variable, "entity.dcids": entity, "select": ["date", "value", "facet"]}
    data = document(get(api(source, params), headers={"X-API-Key": key}))
    if data is None:
        return []
    result = []
    by_entity = data["byVariable"].get(variable, {}).get("byEntity", {})
    for facet in by_entity.get(entity, {}).get("orderedFacets", []):
        details = data["facets"][facet["facetId"]]
        for row in facet["observations"]:
            if row["date"] == year and row["value"] is not None and details.get("provenanceUrl"):
                result.append(dict(id=f"{entity}/{variable}/{year}/{facet['facetId']}", title=f"{variable} — {entity}",
                                   url=details["provenanceUrl"], period=year, kind="observation", value=row["value"],
                                   locator=facet["facetId"], unit=details.get("unit"), attribution=details["importName"]))
    return result[:limit]
