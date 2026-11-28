"""Publisher contracts for release, directory and publication metadata."""
EBI = "https://www.ebi.ac.uk/about/terms-of-use/"
NCBI = "https://www.ncbi.nlm.nih.gov/home/about/policies/"
EINFO = "https://www.ncbi.nlm.nih.gov/books/NBK25499/#chapter4.EInfo"
ESEARCH = "https://www.ebi.ac.uk/ebisearch/apidoc.ebi"
INTERPRO = "https://www.ebi.ac.uk/interpro/api/"
NCBI_ENDPOINT = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/einfo.fcgi"
EBI_ENDPOINT = "https://www.ebi.ac.uk/ebisearch/ws/rest/"
PUBLIC = "Public metadata facts, with a citation to the named provider. File and contributor rights are separate."

# Maps a source to the exact publisher route, public documentation, rights and output scope.
# The release archives are HTTPS directory indexes. No file listed by an index is fetched.
SPECS = {}

def add(key, name, owner, endpoint, docs, terms, operation, kind, note, example="current", aliases=()):
    SPECS[key] = dict(name=name, owner=owner, endpoint=endpoint, docs_url=docs, terms_url=terms,
                      operation=operation, kind=kind, note=note, example=example, aliases=list(aliases))

NCBI_DOMAINS = {
    "clinvar": ("ClinVar", "clinvar", "ClinVar"),
    "pubchem": ("PubChem", "pccompound", "PubChem Compound"),
    "dbsnp": ("dbSNP", "snp", "SNP"),
    "ncbi_gene": ("NCBI Gene", "gene", "Gene"),
    "geo": ("Gene Expression Omnibus", "gds", "GEO DataSets"),
}
for key, (name, db, menu) in NCBI_DOMAINS.items():
    add(key, name, "NCBI / U.S. National Library of Medicine",
        NCBI_ENDPOINT + "?retmode=json&tool=sprut-search&db=" + db, EINFO, NCBI,
        "index_metadata", "index_metadata", f"Last update of the {menu} Entrez index reported by EInfo.", aliases=(menu,))

EBI_DOMAINS = {
    "expression_atlas": ("Expression Atlas", "atlas-experiments", "Expression Atlas Experiments"),
    "single_cell_expression_atlas": ("Single Cell Expression Atlas", "sc-experiments", "Single Cell Expression Atlas Experiments"),
    "intact": ("IntAct", "intact-interactions", "IntAct Interactions"),
    "arrayexpress": ("ArrayExpress / BioStudies", "biostudies-arrayexpress", "ArrayExpress"),
    "pdbe": ("Protein Data Bank in Europe", "pdbe", "PDBe"),
}
for key, (name, domain, label) in EBI_DOMAINS.items():
    add(key, name, "EMBL-EBI", EBI_ENDPOINT + domain + "?format=json", ESEARCH, EBI,
        "index_metadata", "index_metadata", f"Last modification of the owner's EBI Search domain {domain}.",
        aliases=(label, "single-cell-atlas") if key == "single_cell_expression_atlas" else (label,))

add("reactome", "Reactome", "Reactome", "https://reactome.org/ContentService/data/database/version",
    "https://reactome.org/dev/content-service/", "https://reactome.org/license", "release", "database_release", "Current database version.")
add("chembl", "ChEMBL", "EMBL-EBI", "https://www.ebi.ac.uk/chembl/api/data/status.json",
    "https://www.ebi.ac.uk/chembl/api/data/docs", "https://www.ebi.ac.uk/chembl/", "release", "database_release", "ChEMBL database version from its status resource.")
add("ensembl", "Ensembl", "EMBL-EBI", "https://rest.ensembl.org/info/data?content-type=application%2Fjson",
    "https://rest.ensembl.org/documentation/info/data", "https://www.ensembl.org/info/about/legal/index.html",
    "release", "database_release", "Data release(s) served by this Ensembl REST instance.")
add("string", "STRING", "STRING Consortium", "https://string-db.org/api/json/version",
    "https://string-db.org/help/api/", "https://string-db.org/cgi/access", "release", "database_release", "STRING database version.", aliases=("string-db",))
for key, name in (("interpro","InterPro"), ("pfam","Pfam")):
    add(key,name,"EMBL-EBI",INTERPRO,"https://interpro-documentation.readthedocs.io/en/latest/api.html",
        EBI,"release","database_release",f"Version of {name} indexed by InterPro, from databases.{key}.version.")
add("chebi", "ChEBI", "EMBL-EBI", "https://www.ebi.ac.uk/ols4/api/ontologies/chebi",
    "https://www.ebi.ac.uk/ols4/ontologies/chebi", EBI, "release", "ontology_release", "Version of the ChEBI ontology loaded by EMBL-EBI OLS.")
add("ols","Ontology Lookup Service","EMBL-EBI","https://www.ebi.ac.uk/ols4/api/ontologies?size=1",
    "https://www.ebi.ac.uk/ols4/swagger-ui/index.html",EBI,"catalog_metadata","directory_metadata","Number of ontologies listed by the OLS directory.",aliases=("OLS4",))
add("uniprot","UniProt","UniProt Consortium","https://ftp.uniprot.org/pub/databases/uniprot/current_release/knowledgebase/complete/reldate.txt",
    "https://www.uniprot.org/help/downloads","https://www.uniprot.org/help/license","release","database_release","Release number of UniProt Knowledgebase.")
for key, name, version in (("mygene","MyGene.info","v3"),("myvariant","MyVariant.info","v1")):
    host = f"https://{key}.info"
    docs = f"https://docs.{key}.info/en/latest/"
    add(key, name, "BioThings / Scripps Research", host + f"/{version}/metadata", docs, docs + "doc/data.html",
        "build_metadata", "service_build", "Data annotation service build reported by /metadata.")
add("gwas_catalog","GWAS Catalog","NHGRI / EMBL-EBI","https://www.ebi.ac.uk/gwas/rest/api/v2/metadata",
    "https://www.ebi.ac.uk/gwas/docs/file-downloads/",EBI,"release","database_release","Published data release date reported by the v2 API.")
add("cellxgene_census","CELLxGENE Census","Chan Zuckerberg Initiative","https://census.cellxgene.cziscience.com/cellxgene-census/v1/release.json",
    "https://chanzuckerberg.github.io/cellxgene-census/_autosummary/cellxgene_census.get_census_version_directory.html",
    "https://cellxgene.cziscience.com/tos","release","dataset_release","Pinned build pointed to by the Census stable alias.",aliases=("CELLxGENE",))
add("imaging_data_commons","Imaging Data Commons","NCI Imaging Data Commons","https://api.imaging.datacommons.cancer.gov/v3/version",
    "https://api.imaging.datacommons.cancer.gov/v3/docs","https://learn.canceridc.dev/data/downloading-data",
    "release","database_release","IDC data version in idc_version, distinct from API and package versions.",aliases=("NCI IDC",))
add("gtex","GTEx","GTEx Consortium","https://gtexportal.org/api/v2/metadata/dataset",
    "https://gtexportal.org/home/apiPage","https://commonfund.nih.gov/GTEx/data","list_releases","dataset_release","Published GTEx analysis datasets listed by the Portal.")
add("ucsc","UCSC Genome Browser","UC Santa Cruz","https://api.genome.ucsc.edu/list/publicHubs",
    "https://genome.ucsc.edu/goldenPath/help/api.html","https://genome.ucsc.edu/license/","catalog_metadata","directory_metadata",
    "Number of public track hubs in UCSC's directory.")
add("biosimulators","BioSimulators","BioSimulators","https://api.biosimulators.org/simulators/copasi/latest?includeTests=false",
    "https://api.biosimulators.org/openapi.json","https://docs.biosimulations.org/",
    "software_release","software_release","Latest published COPASI software version in the BioSimulators registry.", "copasi")
add("depmap","DepMap","Broad Institute / Figshare+","https://api.figshare.com/v2/articles/25880521/versions/1",
    "https://forum.depmap.org/t/announcing-the-24q2-release/3312","https://forum.depmap.org/t/finding-data-licenses/1243",
    "release_record","dataset_release","Fixed bibliographic citation of the DepMap 24Q2 public deposit, Figshare version 1.","24Q2")
add("primekg","PrimeKG","Harvard Medical School / Harvard Dataverse",
    "https://dataverse.harvard.edu/api/datasets/:persistentId/versions/:latest-published?persistentId=doi%3A10.7910%2FDVN%2FIXA7BM&excludeFiles=true",
    "https://zitniklab.hms.harvard.edu/projects/PrimeKG/","https://dataverse.harvard.edu/dataset.xhtml?persistentId=doi:10.7910/DVN/IXA7BM",
    "release","dataset_release","Published dataset version for the fixed DOI in Harvard Dataverse.")
add("bindingdb","BindingDB","BindingDB / UC San Diego Library","https://library.ucsd.edu/dc/collection/bb03870458.json",
    "https://library.ucsd.edu/dc/collection/bb03870458","https://libraries.universityofcalifornia.edu/wp-content/uploads/2022/06/Final_UC_Libraries_Metadata_Sharing_Policy_May8_2015.pdf",
    "collection_record","collection_metadata","Bibliographic title of BindingDB's long-term archival collection, as deposited at UC San Diego Library.","bb03870458")

# Match only publisher-controlled release directory names, never download publication files.
ARCHIVES = {}
def archive(key,name,owner,endpoint,docs,terms,pattern,note,aliases=()):
    add(key,name,owner,endpoint,docs,terms,"list_releases","archive_release",note,aliases=aliases)
    ARCHIVES[key] = pattern

archive("wikipathways","WikiPathways","WikiPathways","https://data.wikipathways.org/",
        "https://www.wikipathways.org/download.html","https://www.wikipathways.org/",
        r"(\d{8})/?","Dated items in the publisher's release index.")
archive("open_targets","Open Targets Platform","Open Targets / EMBL-EBI","https://ftp.ebi.ac.uk/pub/databases/opentargets/platform/",
        "https://platform-docs.opentargets.org/data-access/datasets","https://platform-docs.opentargets.org/licence",
        r"(\d{2}\.\d{2}(?:\.\d{1,3})?)/","Open Targets Platform release directories in the EMBL-EBI archive.")
archive("alphafold_db","AlphaFold Protein Structure Database","Google DeepMind / EMBL-EBI","https://ftp.ebi.ac.uk/pub/databases/alphafold/",
        "https://alphafold.ebi.ac.uk/download","https://alphafold.ebi.ac.uk/faq",r"(v\d{1,3})/",
        "Versioned directory names in the AlphaFold DB public archive.",aliases=("AlphaFold DB","alphafold",))
archive("igsr","International Genome Sample Resource","IGSR / EMBL-EBI","https://ftp.1000genomes.ebi.ac.uk/vol1/ftp/release/",
        "https://www.internationalgenome.org/data-portal/data-collection/phase-3","https://www.internationalgenome.org/data",
        r"(\d{8})/","Dated directories in the historical 1000 Genomes release collection.",aliases=("1000 Genomes","onekgpd"))
archive("biogrid","BioGRID","BioGRID","https://downloads.thebiogrid.org/BioGRID","https://wiki.thebiogrid.org/doku.php/downloads",
        "https://biogrid-downloads.nyc3.digitaloceanspaces.com/LICENSE.txt",
        r"https://downloads\.thebiogrid\.org/BioGRID/Release-Archive/BIOGRID-(\d+(?:\.\d+){2})/",
        "Release links in the official downloads directory.")
archive("surechembl","SureChEMBL","EMBL-EBI","https://ftp.ebi.ac.uk/pub/databases/chembl/SureChEMBL/bulk_data/",
        "https://www.surechembl.org/","https://www.ebi.ac.uk/about/terms-of-use/",r"(20\d\d-\d\d-\d\d)/",
        "Dated SureChEMBL bulk archive directories. Output contains only the directory date.")
archive("rcsb_pdb","RCSB Protein Data Bank","Worldwide Protein Data Bank / RCSB PDB","https://files.wwpdb.org/pub/pdb/data/status/",
        "https://www.rcsb.org/docs/programmatic-access/file-download-services","https://www.rcsb.org/pages/policies",
        r"(\d{8})/","Weekly PDB archive status-directory datestamps from the shared wwPDB distribution.",aliases=("RCSB PDB",))
archive("ena","European Nucleotide Archive","EMBL-EBI","https://ftp.ebi.ac.uk/pub/databases/ena/sequence/release/doc/",
        "https://www.ebi.ac.uk/about/news/updates-from-data-resources/retirement-periodic-ena-assembledannotated-sequence-release-march-2020/",
        EBI,r"Release_(\d+)","Historical periodic assembled/annotated series. The publisher ended this series at release 143 in 2020.")
add("gnomad","gnomAD","gnomAD Consortium / Broad Institute",
    "https://storage.googleapis.com/storage/v1/b/gcp-public-data--gnomad/o?prefix=release%2F&delimiter=%2F&fields=prefixes",
    "https://gnomad.broadinstitute.org/downloads","https://gnomad.broadinstitute.org/terms",
    "list_releases","archive_release","Numeric release-directory prefixes in the official public gnomAD bucket.")
add("brenda","BRENDA Enzyme Database","BRENDA","https://www.brenda-enzymes.org/download.php",
    "https://www.brenda-enzymes.org/download.php","https://www.brenda-enzymes.org/download.php","release","database_release",
    "Published release label on BRENDA's download information page. Downloading files requires separate acceptance.")
add("human_protein_atlas","Human Protein Atlas","Human Protein Atlas","https://www.proteinatlas.org/about/releases",
    "https://www.proteinatlas.org/about/releases","https://www.proteinatlas.org/about/licence",
    "list_releases","database_release","Version headings in the publisher's release history.", aliases=("HPA",))
add("clinpgx","ClinPGx","CPIC / ClinPGx","https://api.github.com/repos/cpicpgx/cpic-data/releases/latest",
    "https://blog.clinpgx.org/updates-to-the-cpic-database-and-api/","https://api.clinpgx.org/",
    "release","dataset_release","Release of the affiliated CPIC database, published by its maintainers. Scope is CPIC.",aliases=("PharmGKB","CPIC"))
add("sifts","SIFTS","PDBe / EMBL-EBI","https://api.github.com/repos/PDBeurope/SIFTS/releases/latest",
    "https://www.ebi.ac.uk/about/news/updates-from-data-resources/sifts-protein-sequence-structure-mapping/",
    "https://github.com/PDBeurope/SIFTS","software_release","software_release","Tagged release of the PDBe SIFTS software.")
add("ncats_arax","NCATS ARAX","ARAX / Biomedical Data Translator","https://arax.ncats.io/api/arax/v1.4/openapi.json",
    "https://arax.ncats.io/api/arax/v1.4/ui/","https://github.com/RTXteam/RTX",
    "service_metadata","service_contract","Published OpenAPI contract title and API version for the ARAX service.")
add("bioregistry","Bioregistry","Bioregistry","https://bioregistry.io/api/registry/",
    "https://bioregistry.io/openapi.json","https://bioregistry.io/download","directory_record","namespace_metadata",
    "One namespace record authored by Bioregistry. The linked resource is a separate provider.","interpro")

# Canonical namespace IDs actually checked at /api/registry. Namespace metadata can
# describe only a subset of a resource, e.g. kegg.pathway and iuphar.receptor.
PREFIXES = frozenset("""arrayexpress bindingdb biogrid biosimulators brenda chebi chembl
clinvar.variation cosmic.gene dbsnp depmap drugbank ena.embl ensembl geo gnomad gtex
gxa.expt hmdb hpa igsr intact interpro iuphar.receptor kegg.pathway ncbigene ols pdb
pfam pharmgkb pubchem.compound reactome string surechembl ucsc uniprot wikipathways zinc""".split())

# A documentation review can support a restriction without making a live data request.
LIMITED = {
    "cosmic": ("COSMIC","Wellcome Sanger Institute","https://cancer.sanger.ac.uk/cosmic",
              "https://cancer.sanger.ac.uk/cosmic/429.html","blocked",
              "The documented historical file manifest now redirects to login. COSMIC requires registration and appropriate licensing for downloads. Verify a current authorized metadata-only endpoint before enabling."),
    "hmdb": ("Human Metabolome Database","HMDB / The Metabolomics Innovation Centre","https://hmdb.ca/release-notes","https://hmdb.ca/about",
             "manual_only","HMDB places its metadata under CC BY-NC 4.0. The official release-notes URL returned HTTP 403 to the automated review. Use its public citation manually until an authorized metadata endpoint is available."),
    "zinc": ("ZINC","UCSF Irwin and Shoichet laboratories","https://cartblanche22.docking.org/","https://cartblanche22.docking.org/",
             "manual_only","The owner provides a bibliography and restricts redistribution of substantial portions. Verify a publisher-supported citation or version endpoint before automating."),
}

# Scope these licenses to the projected publisher metadata. Citing a release
# never confers rights on its individual deposits, software or linked files.
RIGHTS = {
    "brenda": ("https://creativecommons.org/licenses/by/4.0/", "BRENDA licenses its copyrightable material under CC BY 4.0. Cite BRENDA."),
    "string": ("https://creativecommons.org/licenses/by/4.0/", "Credit STRING for its data under CC BY 4.0."),
    "human_protein_atlas": ("https://creativecommons.org/licenses/by/4.0/", "Credit the Human Protein Atlas for its own material under CC BY 4.0."),
    "uniprot": ("https://creativecommons.org/licenses/by/4.0/", "UniProt applies CC BY 4.0 to its copyrightable database content."),
}
REUSE_NOTES = {
    "bioregistry": "Cite Bioregistry for the prefix and name; imported metadata and the underlying resource can have other terms.",
    "bindingdb": "UC Libraries' metadata sharing policy covers exposed catalog facts. Cite BindingDB and the UC San Diego Library.",
    "depmap": "Cite Broad DepMap (2024), Figshare+, DOI and version. DepMap's third-party data have separate licenses.",
    "primekg": "Cite the PrimeKG deposit DOI and its Dataverse version. Each upstream knowledge source retains its rights.",
    "cellxgene_census": "Cite the pinned Census build. Per-collection license terms remain with their original depositors.",
    "imaging_data_commons": "Cite the IDC data release. Individual collections use their own licenses.",
    "biosimulators": "Cite BioSimulators for the software version. Registry metadata grants no software artifact rights.",
}


# Positive checks recorded by the installed CLI. A new specification starts unverified.
VERIFIED = {
    "build_metadata": frozenset("mygene myvariant".split()),
    "catalog_metadata": frozenset("ols ucsc".split()),
    "collection_record": frozenset("bindingdb".split()),
    "directory_record": frozenset("bioregistry".split()),
    "index_metadata": frozenset("arrayexpress clinvar dbsnp expression_atlas geo intact ncbi_gene pdbe pubchem single_cell_expression_atlas".split()),
    "list_releases": frozenset("alphafold_db biogrid ena gnomad gtex human_protein_atlas igsr open_targets rcsb_pdb surechembl wikipathways".split()),
    "related_publications": frozenset("bioregistry".split()),
    "release": frozenset("brenda cellxgene_census chebi chembl clinpgx ensembl gwas_catalog imaging_data_commons interpro pfam primekg reactome string uniprot".split()),
    "release_record": frozenset("depmap".split()),
    "service_metadata": frozenset("ncats_arax".split()),
    "software_release": frozenset("biosimulators sifts".split()),
}
