import unittest

from factory import corpus, parity
from factory.agent import check_proposal


class ParityAccounting(unittest.TestCase):
    def test_every_field_difference_is_recorded(self):
        d = parity.compare(["J1|4|100|1.00|2.00|0.10|0.75|3.85|5.39"], ["J1|4|100|1.00|2.01|0.10|0.75|3.86|5.40"])
        self.assertEqual({x["field"] for x in d}, {"press", "subtotal", "total"})
        self.assertEqual({x["unit"] for x in d}, {"press", "money", "total"})

    def test_error_versus_value_is_a_divergence(self):
        d = parity.compare(["J1|ERROR|does_not_fit"], ["J1|1|10|0.10|0.20|0.01|0.00|0.31|35.00"])
        self.assertTrue(any(x["field"] == "error" for x in d))

    def test_row_count_drift_is_a_divergence(self):
        self.assertEqual(parity.compare(["a|ERROR|x", "b|ERROR|x"], ["a|ERROR|x"])[0]["field"], "row_count")

    def test_only_approved_register_entries_explain_divergences(self):
        d = [{"id": "J1", "field": "total"}, {"id": "J2", "field": "total"}, {"id": "J1", "field": "press"}]
        reg = [{"field": "total", "jobs": ["J1"]}]
        self.assertEqual(parity.unexplained(d, reg), [{"id": "J2", "field": "total"}, {"id": "J1", "field": "press"}])
        self.assertEqual(parity.unexplained(d, []), d)


class Corpus(unittest.TestCase):
    def test_deterministic_for_a_seed(self):
        self.assertEqual(corpus.generate(200), corpus.generate(200))
        self.assertNotEqual(corpus.generate(200, seed=1), corpus.generate(200, seed=2))

    def test_includes_edge_strata(self):
        jobs = corpus.generate(10)
        self.assertTrue(any("fw=30.0" in j for j in jobs))
        self.assertTrue(any("qty=abc" in j for j in jobs))


class AgentGate(unittest.TestCase):
    def test_forbidden_constructs_are_rejected_before_compiling(self):
        self.assertTrue(check_proposal("var x = System.IO.File.ReadAllText(\"p\");"))
        self.assertTrue(check_proposal("decimal rate = 1m;"))
        self.assertTrue(check_proposal("// unit:total begin"))
        self.assertEqual(check_proposal("public static int Up(Job j) => 1;"), [])


if __name__ == "__main__":
    unittest.main()
