import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from sysreview import cli, extraction, records, rob

RIS = """TY  - JOUR
TI  - Ruxolitinib cream in vitiligo
AU  - Smith, Jane
AU  - Doe, John
PY  - 2023
JO  - Journal of Dermatology
DO  - 10.1000/xyz123
AN  - 12345678
AB  - First line of the abstract
  continued here.
ER  - 

TY  - JOUR
TI  - Second study
PY  - 2021
DO  - 10.1000/abc
ER  - 
"""


class RisTests(unittest.TestCase):
    def test_reads_two_records(self):
        parsed = records.parse_ris(RIS, "pubmed")
        self.assertEqual(len(parsed), 2)
        self.assertEqual(parsed[0]["title"], "Ruxolitinib cream in vitiligo")
        self.assertEqual(parsed[0]["doi"], "10.1000/xyz123")
        self.assertEqual(parsed[0]["pmid"], "12345678")
        self.assertEqual(parsed[0]["authors"], ["Smith, Jane", "Doe, John"])
        self.assertEqual(parsed[0]["source"], "pubmed")

    def test_continuation_line_is_kept(self):
        parsed = records.parse_ris(RIS, "pubmed")
        self.assertIn("continued here", parsed[0]["abstract"])

    def test_pmid_extracted_from_a_prefixed_identifier(self):
        text = "TY  - JOUR\nTI  - X\nAN  - PMID: 98765\nER  - \n"
        self.assertEqual(records.parse_ris(text)[0]["pmid"], "98765")

    def test_empty_export_gives_no_records(self):
        self.assertEqual(records.parse_ris("", "pubmed"), [])


class CsvTests(unittest.TestCase):
    def test_reads_aliases_from_scopus_style_headers(self):
        text = "Authors,Title,Year,DOI,Source title\nSmith J,Study one,2022,10.1/one,Journal A\n"
        parsed = records.parse_csv(text, "scopus")
        self.assertEqual(parsed[0]["title"], "Study one")
        self.assertEqual(parsed[0]["journal"], "Journal A")
        self.assertEqual(parsed[0]["authors"], ["Smith J"])

    def test_rows_without_any_identifier_are_dropped(self):
        self.assertEqual(records.parse_csv("doi,title\n,", "wos"), [])


class ExtractionTests(unittest.TestCase):
    def test_template_has_one_row_of_headers(self):
        text = extraction.blank_csv()
        self.assertEqual(len(text.strip().splitlines()), 1)
        self.assertIn("study_id", text)

    def test_complete_row_passes(self):
        row = {"study_id": "Smith2023", "first_author": "Smith", "year": "2023", "design": "RCT",
               "outcome_name": "repigmentation", "effect_measure": "risk ratio",
               "effect_estimate": "1.8", "ci_lower": "1.2", "ci_upper": "2.6"}
        self.assertEqual(extraction.validate_row(row), [])

    def test_missing_required_field_is_named(self):
        problems = extraction.validate_row({"study_id": "X"})
        self.assertIn("missing first_author", problems)

    def test_reversed_confidence_interval_is_caught(self):
        row = {"study_id": "X", "first_author": "Y", "year": "2020", "design": "cohort",
               "outcome_name": "o", "effect_measure": "HR", "effect_estimate": "2",
               "ci_lower": "3", "ci_upper": "1"}
        self.assertIn("ci_lower is greater than ci_upper", extraction.validate_row(row))

    def test_nr_is_allowed_where_a_number_is_expected(self):
        row = {"study_id": "X", "first_author": "Y", "year": "2020", "design": "cohort",
               "outcome_name": "o", "effect_measure": "HR", "effect_estimate": "2", "ci_lower": "NR"}
        self.assertEqual(extraction.validate_row(row), [])


class RobTests(unittest.TestCase):
    def test_rob2_has_five_domains_and_robins_has_seven(self):
        self.assertEqual(len(rob.template("rob2")["domains"]), 5)
        self.assertEqual(len(rob.template("robins-i")["domains"]), 7)

    def test_unfilled_sheet_is_incomplete(self):
        problems = rob.validate(rob.template("rob2", "S1", "RR"))
        self.assertTrue(any("no valid judgement" in p for p in problems))

    def test_complete_sheet_passes(self):
        sheet = rob.template("rob2", "S1", "RR")
        for domain in sheet["domains"]:
            domain["judgement"] = "low"
        sheet["overall"]["judgement"] = "low"
        self.assertEqual(rob.validate(sheet), [])

    def test_non_low_judgement_needs_a_reason(self):
        sheet = rob.template("robins-i", "S1", "RR")
        for domain in sheet["domains"]:
            domain["judgement"] = "low"
        sheet["overall"]["judgement"] = "moderate"
        sheet["domains"][0]["judgement"] = "serious"
        self.assertIn("confounding is serious but gives no reason", rob.validate(sheet))

    def test_unknown_tool_is_refused(self):
        with self.assertRaises(ValueError):
            rob.template("rob1")


class CliTests(unittest.TestCase):
    def test_search_writes_queries_and_audits(self):
        with tempfile.TemporaryDirectory() as folder:
            pico_path = os.path.join(folder, "pico.json")
            out_path = os.path.join(folder, "searches.json")
            audit_path = os.path.join(folder, "audit.jsonl")
            with open(pico_path, "w") as handle:
                json.dump({"population": ["vitiligo"], "intervention": ["ruxolitinib"]}, handle)
            code = cli.main(["search", "--pico", pico_path, "--out", out_path,
                             "--audit", audit_path, "--actor", "RR"])
            self.assertEqual(code, 0)
            self.assertTrue(os.path.exists(out_path))
            with open(audit_path) as handle:
                entry = json.loads(handle.readline())
            self.assertEqual(entry["action"], "search_built")
            self.assertEqual(entry["actor"], "RR")

    def test_prisma_returns_nonzero_when_counts_do_not_reconcile(self):
        with tempfile.TemporaryDirectory() as folder:
            flow_path = os.path.join(folder, "flow.json")
            with open(flow_path, "w") as handle:
                json.dump({"identified_pubmed": 100, "duplicates_removed": 10,
                           "screened_title_abstract": 95}, handle)
            self.assertEqual(cli.main(["prisma", "--flow", flow_path]), 1)


if __name__ == "__main__":
    unittest.main()
