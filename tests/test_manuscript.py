"""Tests for the manuscript scaffold.

The point of these tests is that the scaffold never invents a sentence: it
carries the numbers it was given and leaves everything else as a marker.
"""

import json
import os
import tempfile
import unittest

from sysreview import cli, manuscript

POOLED = {
    "measure": "OR",
    "random": {"estimate": 0.79, "ci_low": 0.60, "ci_high": 1.04},
    "heterogeneity": {"q": 6.43, "df": 3, "q_p_value": 0.092, "i_squared": 53.3, "tau": 0.202},
    "knapp_hartung": {"ci_low": 0.519, "ci_high": 1.21},
    "egger": {"intercept": -6.3, "intercept_se": 5.35, "slope": 0.958, "t": 0.957,
              "df": 2, "p_value": 0.44, "low_power": True, "k": 4},
    "studies": [{"study": "Smith2023", "effect": 0.8, "se": 0.2}],
}


class ScaffoldTest(unittest.TestCase):
    def test_empty_scaffold_is_all_markers(self):
        text = manuscript.scaffold()
        self.assertGreater(manuscript.count_todos(text), 10)
        self.assertIn("# [TODO:", text)

    def test_numbers_from_the_pooling_are_carried_in(self):
        text = manuscript.scaffold(pooled=POOLED, label="A review")
        self.assertIn("0.79", text)
        self.assertIn("0.6 to 1.04", text)
        self.assertIn("53 percent", text)
        self.assertIn("Knapp-Hartung", text)
        self.assertIn("Egger", text)
        self.assertIn("little power", text)

    def test_interpretation_is_never_written(self):
        text = manuscript.scaffold(pooled=POOLED)
        for word in ("we conclude", "these findings suggest", "this demonstrates"):
            self.assertNotIn(word, text.lower())

    def test_prisma_counts_appear(self):
        text = manuscript.scaffold(prisma={"records_identified": 412, "studies_included": 4})
        self.assertIn("412", text)
        self.assertIn("Studies included in the review", text)

    def test_search_strings_are_included(self):
        text = manuscript.scaffold(searches={"queries": [
            {"database": "pubmed", "query": "vitiligo AND ruxolitinib", "searched_on": "2026-12-05"}]})
        self.assertIn("vitiligo AND ruxolitinib", text)
        self.assertIn("2026-12-05", text)

    def test_a_pooling_error_is_stated_not_hidden(self):
        text = manuscript.scaffold(pooled={"measure": "OR", "error": "only 1 usable study"})
        self.assertIn("No pooled estimate was calculated", text)

    def test_todo_list_reads_back(self):
        text = manuscript.scaffold()
        items = manuscript.todo_list(text)
        self.assertEqual(len(items), manuscript.count_todos(text))
        self.assertTrue(any("confirm the author list" in item for item in items))

    def test_missing_pieces_are_markers_not_guesses(self):
        text = manuscript.scaffold(label="A review")
        self.assertIn("run sysreview search", text)
        self.assertIn("run sysreview prisma", text)
        self.assertIn("run sysreview pool", text)


class CommandLineTest(unittest.TestCase):
    def test_manuscript_from_the_command_line(self):
        directory = tempfile.mkdtemp()
        pooled = os.path.join(directory, "pooled.json")
        with open(pooled, "w", encoding="utf-8") as handle:
            json.dump(POOLED, handle)
        out = os.path.join(directory, "manuscript.md")
        audit = os.path.join(directory, "audit.jsonl")
        code = cli.main(["manuscript", "--pooled", pooled, "--label", "A review",
                         "--out", out, "--audit", audit, "--actor", "RR"])
        self.assertEqual(code, 0)
        with open(out, encoding="utf-8") as handle:
            text = handle.read()
        self.assertIn("A review", text)
        self.assertIn("0.79", text)
        self.assertGreater(manuscript.count_todos(text), 10)
        with open(audit, encoding="utf-8") as handle:
            entries = [json.loads(line) for line in handle if line.strip()]
        self.assertEqual(entries[-1]["action"], "manuscript_scaffolded")
        self.assertEqual(entries[-1]["actor"], "RR")


if __name__ == "__main__":
    unittest.main()
