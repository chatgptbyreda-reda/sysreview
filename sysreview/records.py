"""Import database exports into one record shape.

PubMed, Scopus and Web of Science all export RIS, and all three can export CSV.
Both are read here into the same dictionary, so deduplication and PRISMA counts
see one shape. Nothing is inferred: a field the export does not contain stays
empty.
"""

import csv
import io
import os

RIS_TAGS = {
    "TI": "title", "T1": "title", "DO": "doi", "AU": "author", "PY": "year",
    "Y1": "year", "JO": "journal", "T2": "journal", "JF": "journal",
    "AB": "abstract", "AN": "pmid", "ID": "pmid",
}

CSV_ALIASES = {
    "doi": "doi", "title": "title", "document title": "title", "article title": "title",
    "year": "year", "publication year": "year", "author": "author", "authors": "author",
    "journal": "journal", "source title": "journal", "pmid": "pmid",
    "pubmed id": "pmid", "abstract": "abstract",
}


def empty_record(source=""):
    return {"title": "", "doi": "", "pmid": "", "year": "", "authors": [],
            "journal": "", "abstract": "", "source": source}


def parse_ris(text, source=""):
    records = []
    current = empty_record(source)
    last_tag = None
    for raw_line in text.splitlines():
        line = raw_line.rstrip()
        if not line:
            continue
        if line.startswith("ER"):
            if any([current["title"], current["doi"], current["pmid"]]):
                records.append(current)
            current = empty_record(source)
            last_tag = None
            continue
        if len(line) > 4 and line[2:4] == "  " and line[:2].isupper():
            tag = line[:2]
            rest = line[4:]
            value = rest[2:].strip() if rest[:2] == "- " else rest.strip()
            last_tag = tag
            field = RIS_TAGS.get(tag)
            if field == "author":
                current["authors"].append(value)
            elif field:
                if field == "pmid" and not value.isdigit():
                    value = "".join(ch for ch in value if ch.isdigit())
                current[field] = value
        elif last_tag:
            field = RIS_TAGS.get(last_tag)
            if field and field != "author":
                current[field] = (current[field] + " " + line.strip()).strip()
    if any([current["title"], current["doi"], current["pmid"]]):
        records.append(current)
    return records


def parse_csv(text, source=""):
    reader = csv.DictReader(io.StringIO(text))
    records = []
    for row in reader:
        record = empty_record(source)
        for key, value in row.items():
            if key is None or value is None:
                continue
            field = CSV_ALIASES.get(key.strip().lower())
            if not field:
                continue
            if field == "author":
                record["authors"] = [a.strip() for a in value.replace(";", ",").split(",") if a.strip()]
            else:
                record[field] = value.strip()
        if any([record["title"], record["doi"], record["pmid"]]):
            records.append(record)
    return records


def load(path, source=""):
    """Read one export. The source defaults to the file name, so counts stay attributable."""
    with open(path, encoding="utf-8-sig", errors="replace") as handle:
        text = handle.read()
    label = source or os.path.splitext(os.path.basename(path))[0]
    if path.lower().endswith(".csv"):
        return parse_csv(text, label)
    if path.lower().endswith(".ris"):
        return parse_ris(text, label)
    looks_ris = text.startswith("TY  ") or "\nER  " in text
    return parse_ris(text, label) if looks_ris else parse_csv(text, label)


def load_many(paths):
    records = []
    for path in paths:
        records.extend(load(path))
    return records
