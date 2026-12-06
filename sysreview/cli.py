"""Command line for sysreview.

Every command that changes the review writes a line to the audit log when
--audit is given: who ran it, when, and what it produced.
"""

import argparse
import json
import os
import sys

from . import audit, dedupe, extraction, manuscript, meta, prisma, records, rob, search


def _read_json(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def _write_json(path, data):
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False)


def _log(path, actor, action, subject, detail):
    if path:
        audit.AuditLog(path).record(actor, action, subject, detail)


def cmd_search(args):
    pico = _read_json(args.pico)
    queries = search.build_all(pico, from_year=args.from_year, to_year=args.to_year,
                               language=args.language)
    text = search.appendix_text(queries, pico)
    if args.out:
        _write_json(args.out, {"pico": pico, "queries": queries})
    print(text)
    _log(args.audit, args.actor, "search_built", args.pico,
         {"databases": [q["database"] for q in queries], "from": args.from_year, "to": args.to_year})
    return 0


def cmd_import(args):
    all_records = []
    for spec in args.source:
        label, _, path = spec.partition(":")
        if not path:
            label, path = os.path.splitext(os.path.basename(spec))[0], spec
        found = records.load(path, label)
        print("%s: %d records" % (label, len(found)), file=sys.stderr)
        all_records.extend(found)
    if args.out:
        _write_json(args.out, all_records)
    print("%d records imported" % len(all_records))
    _log(args.audit, args.actor, "records_imported", args.out or "stdout",
         {"sources": args.source, "count": len(all_records)})
    return 0


def cmd_dedupe(args):
    data = _read_json(args.records)
    result = dedupe.dedupe(data)
    if args.out:
        _write_json(args.out, result["unique"])
        _write_json(args.out + ".duplicates.json", result["duplicates"])
    print("%d supplied, %d unique, %d duplicates removed"
          % (result["records_supplied"], result["unique_count"], result["duplicate_count"]))
    _log(args.audit, args.actor, "duplicates_removed", args.out or "stdout",
         {"supplied": result["records_supplied"], "unique": result["unique_count"],
          "duplicates": result["duplicate_count"]})
    return 0


def cmd_prisma(args):
    flow = _read_json(args.flow) if args.flow else prisma.blank_flow()
    print(prisma.render(flow))
    problems = prisma.check(flow)
    _log(args.audit, args.actor, "prisma_counts_recorded", args.flow or "inline",
         {"problems": problems, "flow": flow})
    return 1 if problems else 0


def cmd_extract(args):
    if args.instructions:
        print(extraction.instructions())
    if args.out:
        with open(args.out, "w", encoding="utf-8", newline="") as handle:
            handle.write(extraction.blank_csv())
        print("wrote %s with %d columns" % (args.out, len(extraction.header())), file=sys.stderr)
    else:
        print(extraction.blank_csv())
    _log(args.audit, args.actor, "extraction_template_written", args.out or "stdout", {})
    return 0


def cmd_check_extraction(args):
    rows = extraction.read_rows(args.rows)
    failures = 0
    for index, row in enumerate(rows, start=2):
        problems = extraction.validate_row(row)
        if problems:
            failures += 1
            print("row %d (%s): %s" % (index, row.get("study_id") or "no id", "; ".join(problems)))
    print("%d rows, %d with problems" % (len(rows), failures))
    return 1 if failures else 0


def cmd_rob(args):
    if args.check:
        problems = rob.validate(_read_json(args.check))
        for problem in problems:
            print("  - %s" % problem)
        print("worksheet is %s" % ("complete" if not problems else "incomplete"))
        return 1 if problems else 0
    sheet = rob.template(args.tool, args.study, args.assessor)
    if args.out:
        _write_json(args.out, sheet)
        print("wrote %s (%s)" % (args.out, sheet["tool_name"]), file=sys.stderr)
    else:
        print(json.dumps(sheet, indent=2, ensure_ascii=False))
    _log(args.audit, args.actor, "rob_worksheet_created", args.study,
         {"tool": args.tool, "file": args.out})
    return 0


def cmd_pool(args):
    rows = meta.read_effects(args.effects)
    result = meta.pool(rows, measure=args.measure, label=args.label)
    print(meta.summary_text(result))
    if args.out:
        _write_json(args.out, result)
        print("wrote %s" % args.out, file=sys.stderr)
    if args.forest and not result.get("error"):
        with open(args.forest, "w", encoding="utf-8") as handle:
            handle.write(meta.forest_svg(result))
        print("wrote %s" % args.forest, file=sys.stderr)
    if args.funnel and not result.get("error"):
        with open(args.funnel, "w", encoding="utf-8") as handle:
            handle.write(meta.funnel_svg(result))
        print("wrote %s" % args.funnel, file=sys.stderr)
    _log(args.audit, args.actor, "effects_pooled", args.effects,
         {"measure": args.measure,
          "studies": result.get("k", len(result.get("studies", []))),
          "excluded": result.get("excluded", []),
          "estimate": (result.get("random") or {}).get("estimate"),
          "i_squared": (result.get("heterogeneity") or {}).get("i_squared"),
          "knapp_hartung_ci": [(result.get("knapp_hartung") or {}).get("ci_low"),
                               (result.get("knapp_hartung") or {}).get("ci_high")],
          "egger_p": (result.get("egger") or {}).get("p_value"),
          "error": result.get("error")})
    return 1 if result.get("error") else 0


def cmd_manuscript(args):
    searches = _read_json(args.searches) if args.searches else None
    prisma = _read_json(args.prisma) if args.prisma else None
    pooled = _read_json(args.pooled) if args.pooled else None
    columns = extraction.header() if args.extraction else None
    tools = sorted(rob.TOOLS) if args.rob else None
    text = manuscript.scaffold(searches=searches, prisma=prisma, pooled=pooled,
                               extraction_columns=columns, rob_tools=tools,
                               label=args.label, author=args.author)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as handle:
            handle.write(text)
        print("wrote %s" % args.out, file=sys.stderr)
    else:
        print(text)
    open_items = manuscript.count_todos(text)
    print("%d decisions left for the author" % open_items, file=sys.stderr)
    _log(args.audit, args.actor, "manuscript_scaffolded", args.out or "stdout",
         {"open_decisions": open_items, "from": [p for p in (args.searches, args.prisma, args.pooled) if p]})
    return 0


def build_parser():
    parser = argparse.ArgumentParser(prog="sysreview", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    def common(p):
        p.add_argument("--audit", help="append decisions to this audit log (JSONL)")
        p.add_argument("--actor", default="author", help="who is running this (default: author)")

    p = sub.add_parser("search", help="build reproducible search strings from a PICO file")
    p.add_argument("--pico", required=True, help="JSON file with population/intervention/comparison/outcome lists")
    p.add_argument("--from-year", type=int)
    p.add_argument("--to-year", type=int)
    p.add_argument("--language")
    p.add_argument("--out", help="write the queries as JSON here")
    common(p)
    p.set_defaults(func=cmd_search)

    p = sub.add_parser("import", help="import RIS or CSV exports")
    p.add_argument("--source", action="append", required=True, help="label:path, for example pubmed:export.ris")
    p.add_argument("--out", help="write the records as JSON here")
    common(p)
    p.set_defaults(func=cmd_import)

    p = sub.add_parser("dedupe", help="remove duplicates across databases")
    p.add_argument("--records", required=True)
    p.add_argument("--out", help="write the unique records here; duplicates go to <out>.duplicates.json")
    common(p)
    p.set_defaults(func=cmd_dedupe)

    p = sub.add_parser("prisma", help="print and check the PRISMA 2020 flow counts")
    p.add_argument("--flow", help="JSON file of counts; omit for a blank flow")
    common(p)
    p.set_defaults(func=cmd_prisma)

    p = sub.add_parser("extract", help="write the data-extraction template")
    p.add_argument("--out")
    p.add_argument("--instructions", action="store_true", help="print what each column means")
    common(p)
    p.set_defaults(func=cmd_extract)

    p = sub.add_parser("check-extraction", help="validate a filled extraction table")
    p.add_argument("--rows", required=True)
    common(p)
    p.set_defaults(func=cmd_check_extraction)

    p = sub.add_parser("rob", help="create or check a risk-of-bias worksheet")
    p.add_argument("--tool", default="rob2", choices=sorted(rob.TOOLS))
    p.add_argument("--study", default="")
    p.add_argument("--assessor", default="")
    p.add_argument("--out")
    p.add_argument("--check", help="validate a filled worksheet instead of creating one")
    common(p)
    p.set_defaults(func=cmd_rob)
    p = sub.add_parser("pool", help="pool study effects with a random-effects model")
    p.add_argument("--effects", required=True, help="CSV with study,effect and either se or ci_low and ci_high")
    p.add_argument("--measure", default="MD",
                   choices=sorted(meta.RATIO_MEASURES + meta.LINEAR_MEASURES),
                   help="effect measure; ratio measures are pooled on the log scale")
    p.add_argument("--label", default="", help="title for the forest plot")
    p.add_argument("--out", help="write the full result as JSON here")
    p.add_argument("--forest", help="write an SVG forest plot here")
    p.add_argument("--funnel", help="write an SVG funnel plot here")
    common(p)
    p.set_defaults(func=cmd_pool)
    p = sub.add_parser("manuscript", help="write a manuscript scaffold with placeholders")
    p.add_argument("--searches", help="searches.json from the search command")
    p.add_argument("--prisma", help="PRISMA counts as JSON")
    p.add_argument("--pooled", help="pooled.json from the pool command")
    p.add_argument("--extraction", action="store_true", help="use the standard extraction fields")
    p.add_argument("--rob", action="store_true", help="name the risk-of-bias tools available")
    p.add_argument("--label", default="", help="working title")
    p.add_argument("--author", default="")
    p.add_argument("--out", help="write the Markdown here instead of stdout")
    common(p)
    p.set_defaults(func=cmd_manuscript)
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
