"""Tests for the phase two pooling code.

The numbers in these tests are worked out by hand in the comments so that a
failure points at the arithmetic rather than at the test.
"""

import csv
import json
import os
import tempfile
import unittest

from sysreview import cli, meta


def rows(*items):
    out = []
    for item in items:
        row = {"study": item[0], "effect": str(item[1])}
        if len(item) == 3:
            row["se"] = str(item[2])
        else:
            row["ci_low"] = str(item[2])
            row["ci_high"] = str(item[3])
        out.append(row)
    return out


class ChiSquareTest(unittest.TestCase):
    def test_critical_values(self):
        # the 95th percentile of chi-square with 1, 2 and 5 df
        self.assertAlmostEqual(meta._chi2_sf(3.841459, 1), 0.05, places=4)
        self.assertAlmostEqual(meta._chi2_sf(5.991465, 2), 0.05, places=4)
        self.assertAlmostEqual(meta._chi2_sf(11.070498, 5), 0.05, places=4)

    def test_upper_tail_shrinks(self):
        self.assertGreater(meta._chi2_sf(1.0, 3), meta._chi2_sf(10.0, 3))
        self.assertEqual(meta._chi2_sf(0.0, 3), 1.0)


class PoolTest(unittest.TestCase):
    def test_equal_weights_no_heterogeneity(self):
        # effects 2, 3, 4 with se 1: fixed = 3, Q = 1 + 0 + 1 = 2, df = 2,
        # so tau2 = 0, I2 = 0, and both models give 3 with CI 3 +/- 1.96/sqrt(3)
        result = meta.pool(rows(("A", 2, 1), ("B", 3, 1), ("C", 4, 1)), "MD")
        self.assertEqual(result["k"], 3)
        self.assertAlmostEqual(result["fixed"]["estimate"], 3.0, places=9)
        self.assertAlmostEqual(result["random"]["estimate"], 3.0, places=9)
        self.assertAlmostEqual(result["random"]["ci_low"], 3 - 1.959963984540054 / 3 ** 0.5, places=6)
        self.assertAlmostEqual(result["heterogeneity"]["q"], 2.0, places=9)
        self.assertAlmostEqual(result["heterogeneity"]["i_squared"], 0.0, places=9)
        self.assertAlmostEqual(result["heterogeneity"]["tau_squared"], 0.0, places=9)
        self.assertAlmostEqual(sum(w["weight_percent"] for w in result["weights"]), 100.0, places=6)

    def test_heterogeneity_is_added_to_the_variance(self):
        # effects 0, 2, 4 with se 1: Q = 8, df = 2, C = 2, tau2 = 3,
        # I2 = (8 - 2) / 8 = 75 percent
        result = meta.pool(rows(("A", 0, 1), ("B", 2, 1), ("C", 4, 1)), "MD")
        het = result["heterogeneity"]
        self.assertAlmostEqual(het["q"], 8.0, places=9)
        self.assertAlmostEqual(het["tau_squared"], 3.0, places=9)
        self.assertAlmostEqual(het["i_squared"], 75.0, places=9)
        self.assertAlmostEqual(het["tau"], 3 ** 0.5, places=9)
        # random weights are 1/(1+3) = 0.25 each, so the pooled SE is sqrt(1/0.75)
        self.assertAlmostEqual(result["random"]["estimate"], 2.0, places=9)
        self.assertAlmostEqual(result["random"]["se"], (1 / 0.75) ** 0.5, places=9)
        self.assertTrue(any("I-squared" in flag for flag in result["flags"]))

    def test_confidence_interval_is_converted_to_a_standard_error(self):
        # a symmetric interval on the reported scale gives se = width / (2 * 1.96)
        result = meta.pool(rows(("A", 1.0, 0.0, 2.0), ("B", 1.0, 0.0, 2.0)), "MD")
        self.assertAlmostEqual(result["studies"][0]["se"], 2.0 / (2 * meta.Z_95), places=9)

    def test_ratio_measure_is_pooled_on_the_log_scale(self):
        # two identical odds ratios of 0.5 must pool to 0.5, not to 0.5 by luck
        result = meta.pool(rows(("A", 0.5, 0.3, 0.8), ("B", 0.5, 0.3, 0.8)), "OR")
        self.assertEqual(result["scale"], "log")
        self.assertAlmostEqual(result["random"]["estimate"], 0.5, places=9)
        self.assertAlmostEqual(result["fixed"]["estimate"], 0.5, places=9)
        # the interval is asymmetric on the ratio scale, which is the point
        lower = 0.5 - result["random"]["ci_low"]
        upper = result["random"]["ci_high"] - 0.5
        self.assertGreater(upper, lower)

    def test_a_single_study_is_not_pooled(self):
        result = meta.pool(rows(("A", 1.0, 0.2)), "MD")
        self.assertIn("error", result)
        self.assertNotIn("random", result)
        self.assertIn("nothing was pooled", result["note"])

    def test_unusable_rows_are_named_not_guessed(self):
        result = meta.pool(rows(("A", 1.0, 0.2),
                                ("B", 1.0, 2.0, 1.0),   # interval the wrong way round
                                ("C", 1.0, "")), "MD")
        self.assertEqual(result["k"], 1)
        joined = " ".join(result["excluded"])
        self.assertIn("B", joined)
        self.assertIn("C", joined)

    def test_a_negative_ratio_is_refused(self):
        result = meta.pool(rows(("A", -0.5, 0.1), ("B", 0.5, 0.1)), "OR")
        self.assertEqual(result["k"], 1)
        self.assertIn("above zero", " ".join(result["excluded"]))

    def test_prediction_interval_needs_three_studies(self):
        two = meta.pool(rows(("A", 1, 0.2), ("B", 2, 0.2)), "MD")
        three = meta.pool(rows(("A", 1, 0.2), ("B", 2, 0.2), ("C", 3, 0.2)), "MD")
        self.assertIsNone(two["prediction"])
        self.assertIsNotNone(three["prediction"])
        self.assertLess(three["prediction"]["ci_low"], three["random"]["ci_low"])

    def test_unknown_measure_is_refused(self):
        with self.assertRaises(ValueError):
            meta.pool(rows(("A", 1, 0.2)), "HRR")


class SummaryAndPlotTest(unittest.TestCase):
    def test_summary_states_the_model(self):
        text = meta.summary_text(meta.pool(rows(("A", 1, 0.2), ("B", 2, 0.2)), "MD"))
        self.assertIn("Random effects", text)
        self.assertIn("I-squared", text)
        self.assertIn("author's choices", text)

    def test_forest_plot_has_every_study_and_the_diamond(self):
        result = meta.pool(rows(("Smith2023", 0.8, 0.5, 1.2), ("Jones2021", 0.6, 0.4, 0.9)), "OR",
                           label="Test plot")
        svg = meta.forest_svg(result)
        self.assertTrue(svg.startswith("<svg"))
        self.assertTrue(svg.rstrip().endswith("</svg>"))
        self.assertIn("Smith2023", svg)
        self.assertIn("Jones2021", svg)
        self.assertIn("Test plot", svg)
        self.assertIn("<polygon", svg)

    def test_forest_plot_escapes_markup_in_labels(self):
        result = meta.pool(rows(("A & B <x>", 1, 0.2), ("C", 2, 0.2)), "MD")
        svg = meta.forest_svg(result)
        self.assertIn("&amp;", svg)
        self.assertNotIn("<x>", svg)


class CommandLineTest(unittest.TestCase):
    def test_pool_from_the_command_line(self):
        directory = tempfile.mkdtemp()
        effects = os.path.join(directory, "effects.csv")
        with open(effects, "w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["study", "effect", "ci_low", "ci_high"])
            writer.writerow(["Smith2023", "0.8", "0.5", "1.2"])
            writer.writerow(["Jones2021", "0.6", "0.4", "0.9"])
            writer.writerow(["Ali2022", "1.1", "0.8", "1.5"])
        out = os.path.join(directory, "results.json")
        forest = os.path.join(directory, "forest.svg")
        audit = os.path.join(directory, "audit.jsonl")
        code = cli.main(["pool", "--effects", effects, "--measure", "OR", "--out", out,
                         "--forest", forest, "--audit", audit, "--actor", "RR"])
        self.assertEqual(code, 0)
        with open(out, encoding="utf-8") as handle:
            result = json.load(handle)
        self.assertEqual(result["k"], 3)
        self.assertTrue(os.path.exists(forest))
        with open(audit, encoding="utf-8") as handle:
            entries = [json.loads(line) for line in handle if line.strip()]
        self.assertEqual(entries[-1]["action"], "effects_pooled")
        self.assertEqual(entries[-1]["actor"], "RR")
        self.assertEqual(entries[-1]["detail"]["studies"], 3)

    def test_pool_exits_non_zero_when_nothing_can_be_pooled(self):
        directory = tempfile.mkdtemp()
        effects = os.path.join(directory, "effects.csv")
        with open(effects, "w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["study", "effect", "se"])
            writer.writerow(["OnlyOne", "1.0", "0.2"])
        code = cli.main(["pool", "--effects", effects, "--measure", "MD"])
        self.assertEqual(code, 1)


if __name__ == "__main__":
    unittest.main()
