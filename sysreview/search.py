"""Reproducible search strings for PubMed, Scopus and Web of Science.

A search is only reproducible if the exact string, the field tags, the date it
was run and the date limits are recorded. This module builds the strings from a
PICO frame and returns them together with that metadata, so the appendix of the
review can print what was actually run.
"""

from datetime import date

FIELD_TEMPLATES = {
    "pubmed": '("{term}"[tiab] OR "{term}"[MeSH Terms])',
    "scopus": 'TITLE-ABS-KEY("{term}")',
    "wos": 'TS=("{term}")',
}

DATABASE_NAMES = {
    "pubmed": "PubMed",
    "scopus": "Scopus",
    "wos": "Web of Science Core Collection",
}


def _element_terms(pico, key):
    value = pico.get(key) or []
    if isinstance(value, str):
        value = [value]
    return [term.strip() for term in value if term and term.strip()]


def element_block(pico, key, database):
    terms = _element_terms(pico, key)
    if not terms:
        return ""
    template = FIELD_TEMPLATES[database]
    parts = [template.format(term=term) for term in terms]
    joined = " OR ".join(parts)
    return "(%s)" % joined if len(parts) > 1 else joined


def date_limit(database, from_year=None, to_year=None):
    if not from_year and not to_year:
        return ""
    start = str(from_year or 1900)
    end = str(to_year or date.today().year)
    if database == "pubmed":
        return '("%s/01/01"[Date - Publication] : "%s/12/31"[Date - Publication])' % (start, end)
    if database == "scopus":
        return "PUBYEAR > %s AND PUBYEAR < %s" % (int(start) - 1, int(end) + 1)
    return "PY=(%s-%s)" % (start, end)


def build_query(pico, database, from_year=None, to_year=None, language=None):
    if database not in FIELD_TEMPLATES:
        raise ValueError("unknown database: %s" % database)
    blocks = []
    for key in ("population", "intervention", "comparison", "outcome"):
        block = element_block(pico, key, database)
        if block:
            blocks.append(block)
    if not blocks:
        raise ValueError("the PICO frame is empty: give at least population or intervention")
    query = " AND ".join(blocks)
    limit = date_limit(database, from_year, to_year)
    if limit:
        query = "%s AND %s" % (query, limit)
    if language:
        if database == "pubmed":
            query = "%s AND %s[Language]" % (query, language)
        elif database == "scopus":
            query = "%s AND LANGUAGE(%s)" % (query, language)
        else:
            query = "%s AND LA=(%s)" % (query, language)
    return {
        "database": database,
        "database_name": DATABASE_NAMES[database],
        "query": query,
        "generated_on": date.today().isoformat(),
        "date_limits": {"from": from_year, "to": to_year},
        "language": language,
    }


def build_all(pico, databases=("pubmed", "scopus", "wos"), **limits):
    return [build_query(pico, db, **limits) for db in databases]


def appendix_text(queries, pico=None):
    lines = ["Search strategies", ""]
    if pico:
        for key in ("population", "intervention", "comparison", "outcome"):
            terms = _element_terms(pico, key)
            if terms:
                lines.append("%s: %s" % (key.capitalize(), "; ".join(terms)))
        lines.append("")
    for query in queries:
        lines.append("%s, searched %s" % (query["database_name"], query["generated_on"]))
        lines.append(query["query"])
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"
