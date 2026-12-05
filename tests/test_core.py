import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from sysreview import audit, dedupe, prisma, search

PICO = {
    "population": ["vitiligo", "leukoderma"],
    "intervention": ["ruxolitinib"],
    "comparison": ["placebo"],
    "outcome": ["repigmentation"],
}


class SearchTests(unittest.TestCase):
    def test_pubmed_uses_field_tags_and_ors_synonyms(self):
        query = search.build_query(PICO, "pubmed")["query"]
        self.assertIn('"vitiligo"[tiab]', query)
        self.assertIn(" OR ", query)
        self.assertIn(" AND ", query)

    def test_scopus_uses_title_abs_key(self):
        query = search.build_query(PICO, "scopus")["query"]
        self.assertTrue(query.startswith("(TITLE-ABS-KEY"))

    def test_date_limits_differ_per_database(self):
        self.assertIn("PY=(2015-2026)", search.build_query(PICO, "wos", 2015, 2026)["query"])
        self.assertIn("[Date - Publication]", search.build_query(PICO, "pubmed", 2015, 2026)["query"])
        self.assertIn("PUBYEAR", search.build_query(PICO, "scopus", 2015, 2026)["query"])

    def test_language_limit(self):
        self.assertIn("english[Language]", search.build_query(PICO, "pubmed", language="english")["query"])

    def test_empty_frame_is_refused(self):
        with self.assertRaises(ValueError):
            search.build_query({}, "pubmed")

    def test_unknown_database_is_refused(self):
        with self.assertRaises(ValueError):
            search.build_query(PICO, "embase")

    def test_appendix_records_the_search_date(self):
        text = search.appendix_text(search.build_all(PICO), PICO)
        self.assertIn("searched", text)
        self.assertIn("Population: vitiligo; leukoderma", text)


class DedupeTests(unittest.TestCase):
    def test_doi_match_across_url_forms(self):
        records = [
            {"doi": "10.1000/ABC", "title": "One", "year": 2020, "source": "pubmed"},
            {"doi": "https://doi.org/10.1000/abc", "title": "One again", "year": 2020, "source": "scopus"},
        ]
        result = dedupe.dedupe(records)
        self.assertEqual(result["unique_count"], 1)
        self.assertEqual(result["duplicates"][0]["matched_on"], "doi")

    def test_pmid_match(self):
        records = [
            {"pmid": "123", "title": "Two", "year": 2021, "source": "pubmed"},
            {"pmid": "PMID: 123", "title": "Other", "year": 2021, "source": "wos"},
        ]
        self.assertEqual(dedupe.dedupe(records)["unique_count"], 1)

    def test_title_and_year_match(self):
        records = [
            {"title": "A Study: of Things!", "year": 2019, "source": "scopus"},
            {"title": "a study of things", "year": 2019, "source": "wos"},
        ]
        result = dedupe.dedupe(records)
        self.assertEqual(result["unique_count"], 1)
        self.assertEqual(result["duplicates"][0]["matched_on"], "title_year")

    def test_same_title_different_year_is_kept(self):
        records = [
            {"title": "Same title", "year": 2019, "source": "scopus"},
            {"title": "Same title", "year": 2020, "source": "wos"},
        ]
        self.assertEqual(dedupe.dedupe(records)["unique_count"], 2)

    def test_source_counts_use_supplied_records(self):
        records = [{"source": "pubmed"}, {"source": "pubmed"}, {"source": "scopus"}]
        counts = dedupe.dedupe(records)["counts_by_source"]
        self.assertEqual(counts, {"pubmed": 2, "scopus": 1})


class PrismaTests(unittest.TestCase):
    def test_consistent_flow_has_no_problems(self):
        flow = prisma.blank_flow()
        flow.update(
            identified_pubmed=100, identified_scopus=40, duplicates_removed=30,
            screened_title_abstract=110, excluded_title_abstract=90, reports_sought=20,
            reports_not_retrieved=2, assessed_full_text=18, excluded_full_text=8,
            included_in_review=10, included_in_meta_analysis=7,
        )
        self.assertEqual(prisma.check(flow), [])

    def test_mismatch_is_reported(self):
        flow = prisma.blank_flow()
        flow.update(identified_pubmed=100, duplicates_removed=10, screened_title_abstract=95)
        problems = prisma.check(flow)
        self.assertTrue(any("does not equal screened" in p for p in problems))

    def test_meta_analysis_cannot_exceed_included(self):
        flow = prisma.blank_flow()
        flow.update(identified_pubmed=10, duplicates_removed=0, screened_title_abstract=10,
                    excluded_title_abstract=8, reports_sought=2, reports_not_retrieved=0,
                    assessed_full_text=2, excluded_full_text=1, included_in_review=1,
                    included_in_meta_analysis=3)
        self.assertTrue(any("exceed" in p for p in prisma.check(flow)))


class AuditTests(unittest.TestCase):
    def test_every_entry_carries_time_actor_and_subject(self):
        with tempfile.TemporaryDirectory() as folder:
            log = audit.AuditLog(os.path.join(folder, "audit.jsonl"))
            log.record("author", "decision_exclude", "rec-1", {"reason": "wrong population"})
            entries = log.entries()
            self.assertEqual(len(entries), 1)
            self.assertEqual(entries[0]["actor"], "author")
            self.assertTrue(entries[0]["ts"].endswith("+00:00"))
            self.assertEqual(log.decisions("rec-1")[0]["detail"]["reason"], "wrong population")

    def test_log_is_append_only(self):
        with tempfile.TemporaryDirectory() as folder:
            log = audit.AuditLog(os.path.join(folder, "audit.jsonl"))
            log.record("tool", "search_built", "pubmed")
            log.record("author", "decision_include", "rec-2")
            self.assertEqual(len(log.entries()), 2)


if __name__ == "__main__":
    unittest.main()
