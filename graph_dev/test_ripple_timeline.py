import json
import unittest

from graph_loader import load_graph
from ripple_simulation import pick_default_source, simulate_ripple
from ripple_timeline import DAYS, recovery_factor, ripple_timeline


class RecoveryFactorTests(unittest.TestCase):
    def test_full_strength_on_day_zero(self):
        self.assertEqual(recovery_factor(0, 80), 1.0)

    def test_half_way_is_half(self):
        self.assertEqual(recovery_factor(40, 80), 0.5)

    def test_zero_when_fully_recovered(self):
        self.assertEqual(recovery_factor(80, 80), 0.0)

    def test_never_goes_below_zero(self):
        self.assertEqual(recovery_factor(200, 80), 0.0)

    def test_zero_recovery_days_is_safe(self):
        self.assertEqual(recovery_factor(10, 0), 0.0)


class RippleTimelineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.G = load_graph()
        cls.source = pick_default_source(cls.G)
        cls.result = ripple_timeline(cls.G, cls.source, 50)

    def test_has_one_step_per_day(self):
        self.assertEqual([s["day"] for s in self.result["timeline"]], list(DAYS))

    def test_day_zero_matches_the_ripple_simulation(self):
        base = {r["node_id"]: r["impact"] for r in simulate_ripple(self.G, self.source, 50)}
        day0 = {a["node_id"]: a["impact"] for a in self.result["timeline"][0]["affected"]}
        self.assertEqual(day0, base)

    def test_impact_never_increases_over_time(self):
        previous = None
        for step in self.result["timeline"]:
            current = {a["node_id"]: a["impact"] for a in step["affected"]}
            if previous:
                for node, impact in current.items():
                    self.assertLessEqual(impact, previous[node])
            previous = current

    def test_risk_level_counts_add_up(self):
        for step in self.result["timeline"]:
            self.assertEqual(sum(step["by_risk_level"].values()), len(step["affected"]))

    def test_uses_the_real_recovery_time_of_the_supplier(self):
        real = self.G.nodes[self.source]["avg_full_recovery_days"]
        self.assertEqual(self.result["recovery_days"], round(real, 1))

    def test_retailer_has_nothing_to_recover_from(self):
        retailer = next(n for n, d in self.G.nodes(data=True) if d["node_type"] == "retailer")
        result = ripple_timeline(self.G, retailer, 50)
        for step in result["timeline"]:
            self.assertEqual(step["affected"], [])

    def test_result_can_be_saved_as_json(self):
        json.dumps(self.result)


if __name__ == "__main__":
    unittest.main(verbosity=2)
