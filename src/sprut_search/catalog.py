"""Registry of public source operations and the full catalog entry point."""

from . import catalog_lookup
from .catalog_lookup import local_display as local_display, source_id as source_id


def families():
    from . import catalog_core, catalog_life, catalog_literature, catalog_public, catalog_statistics
    return catalog_core, catalog_literature, catalog_statistics, catalog_public, catalog_life


def entries():
    return catalog_lookup.entries(families())


PRIORITY = ("verified_default", "verified_opt_in", "implemented_unverified", "pending", "manual_only", "blocked")


def status(entry):
    states = {op["status"] for op in entry["operations"].values()}
    return next(s for s in PRIORITY if s in states)


def lookup(source, method, value="", *, profile="free-only", limit=3, dry_run=False):
    return catalog_lookup.lookup(
        source, method, value, families=families(), profile=profile, limit=limit, dry_run=dry_run
    )
