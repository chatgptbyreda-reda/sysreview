"""Deduplicate records exported from several databases.

Matching runs in three passes, strongest first: DOI, then PubMed ID, then a
normalised title with the same year. The pass that matched is recorded, so the
audit trail can show why a record was dropped.
"""

import re

WS_RE = re.compile(r"\s+")
NON_ALNUM_RE = re.compile(r"[^a-z0-9 ]+")


def normalise_doi(doi):
    if not doi:
        return ""
    value = doi.strip().lower()
    value = re.sub(r"^(https?://(dx\.)?doi\.org/|doi:)", "", value)
    return value.strip(" .;")


def normalise_pmid(pmid):
    if pmid is None:
        return ""
    value = str(pmid).strip().lower()
    value = re.sub(r"^pmid:?\s*", "", value)
    return value


def normalise_title(title):
    if not title:
        return ""
    value = title.lower()
    value = NON_ALNUM_RE.sub(" ", value)
    return WS_RE.sub(" ", value).strip()


def record_key(record):
    return (
        normalise_doi(record.get("doi")),
        normalise_pmid(record.get("pmid")),
        normalise_title(record.get("title")),
        str(record.get("year") or "").strip(),
    )


def dedupe(records):
    by_doi = {}
    by_pmid = {}
    by_title_year = {}
    unique = []
    duplicates = []

    for record in records:
        doi, pmid, title, year = record_key(record)
        reason = ""
        if doi and doi in by_doi:
            reason = "doi"
        elif pmid and pmid in by_pmid:
            reason = "pmid"
        elif title and (title, year) in by_title_year:
            reason = "title_year"

        if reason:
            duplicates.append({"record": record, "matched_on": reason})
            continue

        unique.append(record)
        if doi:
            by_doi[doi] = record
        if pmid:
            by_pmid[pmid] = record
        if title:
            by_title_year[(title, year)] = record

    counts_by_source = {}
    for record in records:
        source = record.get("source") or "unknown"
        counts_by_source[source] = counts_by_source.get(source, 0) + 1

    return {
        "records_supplied": len(records),
        "unique": unique,
        "duplicates": duplicates,
        "unique_count": len(unique),
        "duplicate_count": len(duplicates),
        "counts_by_source": counts_by_source,
    }
