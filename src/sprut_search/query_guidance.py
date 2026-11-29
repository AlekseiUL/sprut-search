"""How to choose and query the operations that SPRUT actually exposes."""

from .catalog_life_data import SPECS


# Each pair describes an information need and the value to pass to catalog().
# Keep examples, result fields, limits and access terms in the operation registry.
_RULES = {
    ("crossref", "search"): (
        "Identify a scholarly publication from an incomplete citation across disciplines.",
        "Combine distinctive title words with the first author's surname. Add the journal or year if known."),
    ("crossref", "resolve_doi"): (
        "Check a publication's registered citation, relations or recorded integrity signals.",
        "Pass the publication DOI alone. Follow a linked correction or retraction to verify its scope."),
    ("datacite", "search"): (
        "Find a citable dataset, software deposit or other research output.",
        "Use the project or instrument name and the measured variable. Check the returned object type and version."),
    ("datacite", "resolve_doi"): (
        "Identify a deposited research object or establish the version cited by its authors.",
        "Pass its DOI. Check the object type, version and related identifiers before citing a specific release."),
    ("eric", "search"): (
        "Find education studies or reports for a teaching method and learner group.",
        "Use the English name of the method plus the grade, learner group or outcome central to the question."),
    ("eric", "resolve_eric"): (
        "Verify a specific ERIC journal record or education document.",
        "Keep the ED or EJ prefix and all digits from the accession."),
    ("europe_pmc", "search"): (
        "Find life-science publications or identify an article that may have a readable PMC copy.",
        "Use distinctive title words, or the population, exposure and measured outcome. Check the PMCID for a reading route."),
    ("europe_pmc", "resolve_doi"): (
        "Find the PMID or PMCID linked by Europe PMC to an article DOI.",
        "Pass the article DOI. Check the IDs and availability in the returned record."),
    ("europe_pmc", "resolve_pmid"): (
        "Find an article and its archive cross-reference from its PubMed number.",
        "Pass the numeric PMID. Use the PMCID from the matching record for archive reading."),
    ("europe_pmc", "resolve_pmcid"): (
        "Check a PMC article's bibliography and available identifiers in Europe PMC.",
        "Pass the PMCID, including its PMC prefix."),
    ("arxiv", "search"): (
        "Find a preprint in fields such as physics, mathematics, astronomy or computer science.",
        'Use a few distinctive words for topic search. To look for a named tool in the authors’ abstracts, put its name in double quotes and add required topic words outside them, e.g. "Example Framework" turbines. Inspect the returned abstract sentence for actual use.'),
    ("arxiv", "resolve"): (
        "Identify a preprint or the exact revision cited by an author.",
        "Copy the arXiv ID and retain vN for a specific revision. Treat any journal DOI as a related publication."),
    ("pubmed", "search"): (
        "Find biomedical citations for a population, comparison and measured outcome.",
        "Use specific English terms. Group synonyms with OR and combine concepts with AND in the PubMed query."),
    ("pubmed", "resolve"): (
        "Verify a PubMed citation and find its DOI or PMC cross-reference.",
        "Pass its numeric PMID. Preserve any identity conflict reported by the index."),
    ("pmc", "search"): (
        "Find archive records for articles on a biomedical topic.",
        "Use distinctive title words or an English subject phrase. Retain the PMCID to check a licensed passage."),
    ("pmc", "resolve"): (
        "Check the identity of one archived article before reading it.",
        "Pass its PMCID with the PMC prefix. Check linked identifiers against the citation."),
    ("openalex", "search"): (
        "Find a work across disciplines when the citation or title is incomplete.",
        "Start with distinctive title words or a focused subject phrase. Save the matching Work ID for exact lookup."),
    ("openalex", "search_free_key"): (
        "Search OpenAlex through an explicitly enabled free personal account.",
        "Use the same title words or subject phrase as anonymous search. Keep the owner's key in local configuration."),
    ("openalex", "resolve"): (
        "Check one OpenAlex work, its indexed references or reported open-access location.",
        "Pass the W-prefixed Work ID or the DOI. Cite the primary publication when interpreting findings."),
    ("openaire", "search"): (
        "Find research outputs across repositories or identify a project's related deposits.",
        "Use the distinctive output or project name and one subject term. Inspect object type and member identifiers."),
    ("openaire", "resolve"): (
        "Find the OpenAIRE Graph record containing a DOI and its project links.",
        "Pass the DOI. A graph record can group several member DOIs, so verify the release in its repository."),
    ("doaj", "search"): (
        "Discover articles in journals indexed by the Directory of Open Access Journals.",
        "Use distinctive article title words or a focused subject phrase. Check the publisher record for reuse terms."),
    ("doaj", "resolve"): (
        "Verify a specific DOAJ article entry and retrieve its bibliographic DOI when available.",
        "Use the 32-character hexadecimal DOAJ article ID from the article link."),
    ("hal", "search"): (
        "Find deposited papers, reports, conference contributions or theses in HAL.",
        "Use words from the title in its original language and a distinctive subject or author. Check the deposit type."),
    ("hal", "resolve"): (
        "Verify a HAL deposit and, if needed, the revision an author used.",
        "Pass the HAL record ID, including its archive prefix. Append vN to select an exact revision."),
    ("zenodo", "search"): (
        "Find a public deposit for a dataset, project or software release on Zenodo.",
        "Use the dataset or project name and one distinctive topic or instrument. Select a record with the requested version."),
    ("zenodo", "resolve"): (
        "Verify the identity, version and relations of a Zenodo deposit.",
        "Pass the numeric record ID from the deposit page. Distinguish the recorded version DOI from the concept DOI."),
    ("zenodo", "file_manifest"): (
        "Check which file names, sizes or checksums are listed for a particular Zenodo deposit.",
        "Pass the numeric record ID of that version. The limit bounds the number of file entries returned."),
    ("zenodo", "oai_record"): (
        "Check repository metadata when a citation supplies a Zenodo OAI identifier.",
        "Pass the complete oai:zenodo.org: identifier including the record number."),
    ("harvard_dataverse", "search"): (
        "Find published datasets in Harvard Dataverse.",
        "Use the study name, location or measured variable. Check the DOI and reported version in matching dataset records."),
    ("harvard_dataverse", "resolve"): (
        "Verify the title and version of a published Harvard Dataverse dataset.",
        "Pass the dataset DOI. Append #major.minor to pin a version, or omit it for the latest published version."),
    ("harvard_dataverse", "file_manifest"): (
        "Inspect file labels, access flags or checksums for one published Harvard Dataverse version.",
        "Pass the dataset DOI with #major.minor for reproducibility. The limit bounds the number of reported files."),
    ("re3data", "search"): (
        "Choose a research data repository by name or subject.",
        "Use a repository name or field. Follow the repository record to search its own dataset catalogue."),
    ("re3data", "resolve"): (
        "Check a repository's identity in re3data.",
        "Pass its r3d-prefixed registry ID with all nine digits."),
    ("github", "search"): (
        "Find the public source repository for a named scientific software project.",
        "Use the project name with in:name when known. Verify the owner before looking up a release."),
    ("github", "resolve"): (
        "Check the identity and reported license of a public software repository.",
        "Pass owner/repository with both components as shown on GitHub."),
    ("github", "latest_release"): (
        "Identify the most recent published GitHub release for a known project.",
        "Pass owner/repository. Cite the returned release tag and link. Projects that publish only tags can have no release record."),
    ("software_heritage", "search"): (
        "Find an archived software origin when part of its repository URL is known.",
        "Enter a distinctive substring of the public origin URL, such as the owner and repository name."),
    ("software_heritage", "resolve"): (
        "Check an archived object by its persistent Software Heritage identifier.",
        "Pass the core SWHID with version, object type and 40 lowercase hexadecimal characters. Omit contextual qualifiers."),
    ("opencitations", "references"): (
        "Find outgoing indexed references from a known publication.",
        "Pass the DOI of the citing work. Read each returned relation from citing to cited."),
    ("opencitations", "citations"): (
        "Find indexed works that cite a known publication.",
        "Pass the DOI of the cited work. The citing side identifies a candidate to inspect."),
    ("unpaywall", "resolve"): (
        "Locate a reported open-access landing page or version for a known DOI.",
        "Pass the article DOI. The owner's contact is configured locally. Check rights on the returned version before quoting."),
    ("clinicaltrials", "search"): (
        "Find trial registrations by study name, condition or intervention.",
        "Use a trial acronym or a focused condition and intervention. Select the matching registration by title and NCT ID."),
    ("clinicaltrials", "resolve"): (
        "Verify a named trial registration and its update date.",
        "Pass uppercase NCT followed by its eight digits."),
    ("clinicaltrials", "results_status"): (
        "Check whether summary results were posted and how many outcome measures were listed.",
        "Pass the NCT ID. Cite the posting status or count. For a treatment effect, check the primary publication."),
    ("nasa_ntrs", "search"): (
        "Find a NASA technical report or aerospace research citation.",
        "Start with the mission and one technical term. If unrelated titles dominate, try the rare component name alone. Verify the title, mission and version of the hardware."),
    ("nasa_ntrs", "resolve"): (
        "Verify the title and publication information of a known NTRS report.",
        "Use the numeric NTRS citation ID from the catalogue page."),
    ("inspire_hep", "search"): (
        "Find high-energy physics literature, including a collaboration's observation paper.",
        "Use a distinctive event ID, experiment or collaboration name and words from the known title."),
    ("inspire_hep", "resolve"): (
        "Verify an INSPIRE literature entry and recover its reported DOI.",
        "Use the numeric INSPIRE control number from the literature record."),
    ("wikidata", "search"): (
        "Disambiguate an entity name or find its Wikidata identifier.",
        "Use its English label or English alias. Inspect the returned item before using its QID elsewhere."),
    ("wikidata", "resolve"): (
        "Check which entity a Wikidata item ID identifies.",
        "Use uppercase Q followed by its digits. This operation reads the item label."),
    ("open_library", "search"): (
        "Identify a book as a work across its editions.",
        "Use the title and the author's surname. Compare the returned work and first publication year when available."),
    ("open_library", "resolve"): (
        "Verify a known Open Library work.",
        "Use the OL identifier ending in W from the work page. An edition has a different identifier."),
    ("dblp", "search"): (
        "Locate a computer science paper or conference publication.",
        "Use the author's surname and distinctive title words. Preserve a service refusal and the source status."),
    ("dblp", "resolve"): (
        "Verify a publication with a known dblp key.",
        "Copy the slash-separated publication key from the record URL, excluding /rec/ and the file extension."),
    ("openml", "search_name"): (
        "Find registered versions of a dataset whose OpenML name is known.",
        "Pass the complete dataset name. Match the version and ID, then read number_of_instances if available. Use resolve on that ID for the case-sensitive target attribute."),
    ("openml", "resolve"): (
        "Check the name and version of an OpenML dataset.",
        "Give the numeric dataset ID. Preserve the spelling of default_target_attribute. For the row count, follow field_urls.number_of_instances or use search_name and match the same ID."),
    ("world_bank", "observation"): (
        "Get the value of a named World Bank indicator for one country and year.",
        "Use country ISO3/indicator code/four-digit year. Use SP.POP.TOTL for total population. For any other measure match the series definition, units and group before submitting its code."),
    ("us_treasury", "observation"): (
        "Look up Treasury reporting exchange rates published for a given date.",
        "Pass the reporting date as YYYY-MM-DD, or latest. Check the named currency in the returned rows and retain the units."),
    ("noaa_cdo", "resolve"): (
        "Check the identity and period of coverage of a NOAA Climate Data Online dataset.",
        "Pass its CDO dataset ID. Cite the catalogue coverage as metadata."),
    ("fred", "resolve"): (
        "Check the identity and units of a FRED economic series.",
        "Pass its series code alone. Use the result for the series definition. A dated observation needs a separate source."),
    ("data_commons", "observation"): (
        "Get a statistical observation with the source of its import into Data Commons.",
        "Separate the entity DCID, statistical variable DCID and four-digit year with spaces. Retain the facet and its attribution."),
    ("usgs", "search"): (
        "Find earthquakes in a specific UTC day above a chosen minimum magnitude.",
        "Use YYYY-MM-DD/minimum-magnitude. Check the origin time, event ID and magnitude scale against the requested event."),
    ("usgs", "resolve"): (
        "Verify the origin time and magnitude of a known USGS ComCat event.",
        "Copy the complete event ID from the event page, including its prefix and any suffix."),
    ("gbif", "match"): (
        "Resolve a scientific name against the GBIF taxonomic backbone.",
        "Pass one Latin scientific name, ideally the full binomial for a species. Only exact matches are returned."),
    ("openfda", "release"): (
        "Check an openFDA dataset's manifest date and reported record count.",
        "Use the lowercase area/dataset name shown in the download manifest. The response describes the dataset release."),
    ("epo_ops", "resolve"): (
        "Check the bibliographic identity of an EP patent publication.",
        "Use the EP publication number, a dot and the kind code. Keep the owner's token in local configuration."),
    ("uspto", "resolve"): (
        "Check bibliographic metadata for a US patent application.",
        "Use the eight-digit application number without punctuation. Keep any leading zeros."),
    ("common_crawl", "capture"): (
        "Check for a capture of one known public URL in the configured historical crawl.",
        "Pass the exact public HTTP(S) URL, including its path. Omit wildcards, query strings, credentials, ports and fragments."),
    ("bioregistry", "directory_record"): (
        "Identify a biological database namespace described by Bioregistry.",
        "Pass a supported namespace prefix. Cite Bioregistry as the author of this directory entry."),
    ("bioregistry", "related_publications"): (
        "Find bibliography that Bioregistry associates with a database namespace.",
        "Pass the supported namespace prefix alone. Follow the returned DOI or PMID to verify the publication itself."),
    ("kegg", "release"): (
        "Check the global KEGG release label.",
        "Use the literal input shown in example."),
    ("gtopdb", "reference"): (
        "Verify a bibliographic record in the Guide to PHARMACOLOGY.",
        "Use the numeric reference ID from that guide."),
    ("drugbank", "list_releases"): (
        "Check which DrugBank release versions the publisher lists.",
        "Use the literal input shown in example."),
    ("metabolomics_workbench", "study_record"): (
        "Verify the bibliographic title and identifier of a named study.",
        "Use the study accession with uppercase ST and its digits."),
}

_PASSAGE = (
    "Read a specific attributable, licensed passage from a known archived article.",
    "Append # and the exact JATS locator to the PMCID. Copy the locator from evidence for this article. "
    "If it is unknown, use research to look for a relevant passage first.",
)
_RULES["europe_pmc", "read_licensed_passage"] = _PASSAGE
_RULES["pmc", "passage"] = _PASSAGE
for _archive in ("biorxiv", "medrxiv"):
    _RULES[_archive, "resolve"] = (
        f"Verify the bibliographic versions of a preprint deposited in {_archive}.",
        "Pass the preprint DOI without a version suffix. Cite the returned manuscript version. "
        "A journal DOI in its relations belongs to a separate publication.",
    )

_MANUAL = {
    "rsl": ("Find a Russian-language book or dissertation in the Russian State Library catalogue.",
            "Enter the author's Russian surname and distinctive words from the original title."),
    "cyberleninka": ("Find a Russian-language article in CyberLeninka.",
                     "Use Russian title or subject terms, then check the author and licence on the article page."),
    "google_scholar": ("Find a scholarly work through the Google Scholar website.",
                       "Use a distinctive title in quotes and the author's surname, then follow the publisher link."),
    "google_patents": ("Find a patent document using Google Patents.",
                       "Use the known publication number, or a distinctive technical term with the applicant name."),
    "espacenet": ("Find a patent publication or family in Espacenet.",
                  "Start with the office prefix and publication number. Check the kind code and family member."),
    "wipo_patentscope": ("Find an international patent publication in PATENTSCOPE.",
                         "Enter its WO publication number when available, or the applicant and invention title."),
    "hmdb": ("Check the publisher's release notes or citation for HMDB.",
             "Read the citation or release label on the public publisher page."),
    "zinc": ("Check a publisher citation or public description of the ZINC resource.",
             "Read the cited bibliography on the publisher page."),
}
_BLOCKED = {
    "cosmic": "Check the access conditions for a COSMIC catalogue citation.",
    "semantic_scholar": "Check whether automated Semantic Scholar discovery is available under the recorded terms.",
}


def for_operation(source, method, op):
    """Return English guidance alongside a registry operation's example, rights and proof."""
    state = op["status"]
    if state == "blocked":
        when = _BLOCKED.get(source, "Check why this operation is unavailable.")
        return {"when": when, "how": "Report the recorded access restriction. Skip this automated lookup."}
    if state == "manual_only":
        when, how = _MANUAL.get(source, ("Consult the publisher's public catalogue.", "Use its published lookup form."))
        return {"when": when, "how": "Open the official link manually. " + how}
    if state == "pending":
        return {"when": "Inspect the current implementation status.", "how": "Skip this operation until it has a supported route."}

    if (source, method) in _RULES:
        when, how = _RULES[source, method]
    elif source in SPECS and method == SPECS[source]["operation"]:
        # These adapters accept a single registered selector. Their publisher-specific
        # notes distinguish index updates, archival dates, data releases and software.
        when = SPECS[source]["note"]
        how = f"Pass the literal {op['example']!r}. Cite the publisher and the specific metadata described here."
    else:
        when = f"Look up {op['material']}."
        how = f"Use the registry input format ({op['identifiers']}) and check the example."

    if op.get("delivery") == "local_display_only":
        how += " Available only to an eligible person in a local interactive terminal. Agents must skip this call."
    elif state == "implemented_unverified":
        how += " A successful live lookup is unverified. Check access before calling."
    return {"when": when, "how": how}
