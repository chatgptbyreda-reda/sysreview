"""Tests for the Knapp-Hartung adjustment, Egger's test and the funnel plot."""

import re
import unittest

from sysreview import meta, stats


def rows(*items):
    return [{"study": i[0], "effect": str(i[1]), "ci_low": str(i[2]), "ci_high": str(i[3])}
            for i in items]


SYMMETRIC = rows(("A", 0.8, 0.5, 1.2), ("B", 1.2, 0.9, 1.6),
                 ("C", 1.0, 0.6, 1.6), ("D", 0.9, 0.7, 1.2))


class TDistributionTest(unittest.TestCase):
    def test_two_sided_p_values(self):
        # textbook values for the t distribution
        self.assertAlmostEqual(stats.t_two_sided_p(2.228, 10), 0.05, places=3)
        self.assertAlmostEqual(stats.t_two_sided_p(3.0, 5), 0.0301, places=3)
        self.assertAlmostEqual(stats.t_two_sided_p(1.96, 1000), 0.0503, places=3)
        self.assertAlmostEqual(stats.t_two_sided_p(0.0, 8), 1.0, places=9)


class KnappHartungTest(unittest.TestCase):
    def test_point_estimate_matches_random_effects(self):
        result = meta.pool(SYMMETRIC, "OR")
        self.assertAlmostEqual(result["knapp_hartung"]["estimate"], result["random"]["estimate"], places=9)

    def test_interval_is_wider_than_the_model_based_one(self):
        # with few studies and heterogeneity the adjusted interval must be wider
        result = meta.pool(SYMMETRIC, "OR")
        kh = result["knapp_hartung"]
        dl = result["random"]
        self.assertGreater(kh["ci_high"] - kh["ci_low"], dl["ci_high"] - dl["ci_low"])

    def test_degrees_of_freedom(self):
        result = meta.pool(SYMMETRIC, "OR")
        self.assertEqual(result["knapp_hartung"]["df"], len(SYMMETRIC) - 1)

    def test_absent_when_nothing_is_pooled(self):
        result = meta.pool(rows(("A", 0.8, 0.5, 1.2)), "OR")
        self.assertNotIn("knapp_hartung", result)


class EggerTest(unittest.TestCase):
    def test_symmetric_studies_do_not_signal_bias(self):
        result = meta.pool(SYMMETRIC, "OR")
        egger = result["egger"]
        self.assertGreater(egger["p_value"], 0.05)
        self.assertEqual(egger["df"], len(SYMMETRIC) - 2)

    def test_it_says_it_has_little_power_below_ten_studies(self):
        egger = meta.pool(SYMMETRIC, "OR")["egger"]
        self.assertTrue(egger["low_power"])
        self.assertIn("little power", egger["note"])

    def test_two_studies_are_not_tested(self):
        egger = stats.egger([{"study": "A", "y": 0.1, "se": 0.2},
                             {"study": "B", "y": 0.2, "se": 0.3}])
        self.assertIn("error", egger)

    def test_identical_precision_is_refused(self):
        studies = [{"study": "A", "y": 0.1, "se": 0.2}, {"study": "B", "y": 0.3, "se": 0.2},
                   {"study": "C", "y": 0.2, "se": 0.2}]
        self.assertIn("error", stats.egger(studies))

    def test_summary_carries_the_warning(self):
        text = meta.summary_text(meta.pool(SYMMETRIC, "OR"))
        self.assertIn("Egger", text)
        self.assertIn("little power", text)


class FunnelPlotTest(unittest.TestCase):
    def test_plot_has_the_studies_and_the_funnel(self):
        result = meta.pool(SYMMETRIC, "OR", label="Funnel check")
        svg = meta.funnel_svg(result)
        self.assertTrue(svg.startswith("<svg"))
        self.assertTrue(svg.rstrip().endswith("</svg>"))
        self.assertIn("Funnel check", svg)
        for label in ("A", "B", "C", "D"):
            self.assertIn(">%s<" % label, svg)
        self.assertIn("<polyline", svg)
        self.assertIn("precision", svg)

    def test_empty_result_plots_nothing(self):
        svg = meta.funnel_svg({"studies": [], "measure": "OR"})
        self.assertIn("nothing to plot", svg)

    def test_two_studies_at_the_same_spot_do_not_share_a_label_position(self):
        result = meta.pool(rows(("A", 0.8, 0.5, 1.2), ("B", 0.8, 0.5, 1.2),
                                ("C", 1.0, 0.6, 1.6)), "OR")
        svg = meta.funnel_svg(result)
        ys = re.findall(r'<text x="[0-9.]+" y="([0-9.]+)" fill="#333" font-size="11">', svg)
        self.assertEqual(len(ys), 3)
        self.assertEqual(len(set(ys)), 3)

    def test_labels_are_escaped(self):
        result = meta.pool(rows(("A & B", 0.8, 0.5, 1.2), ("C <x>", 1.1, 0.9, 1.4)), "OR")
        svg = meta.funnel_svg(result)
        self.assertIn("&amp;", svg)
        self.assertNotIn("<x>", svg)


if __name__ == "__main__":
    unittest.main()
