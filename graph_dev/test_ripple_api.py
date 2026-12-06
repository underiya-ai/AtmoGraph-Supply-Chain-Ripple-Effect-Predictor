import json
import unittest

from ripple_api import ripple_for_api
from ripple_timeline import DAYS


class RippleApiTests(unittest.TestCase):
    def setUp(self):
        self.good_node = "SUP-I1-R1-T2"

    def test_good_call_returns_json_ready_dict(self):
        result = ripple_for_api(self.good_node, severity=50, day=0)
        json.dumps(result)  # must not raise
        self.assertEqual(result["disrupted_node"], self.good_node)
        self.assertEqual(result["day"], 0)

    def test_counts_add_up(self):
        for day in DAYS:
            result = ripple_for_api(self.good_node, severity=50, day=day)
            self.assertEqual(sum(result["by_risk_level"].values()), result["total_affected"])

    def test_node_id_spaces_are_trimmed(self):
        result = ripple_for_api("  " + self.good_node + "  ", severity=50, day=0)
        self.assertEqual(result["disrupted_node"], self.good_node)

    def test_unknown_node_is_rejected(self):
        with self.assertRaises(ValueError):
            ripple_for_api("XXX", severity=50, day=0)

    def test_empty_node_is_rejected(self):
        with self.assertRaises(ValueError):
            ripple_for_api("", severity=50, day=0)

    def test_retailer_is_rejected(self):
        with self.assertRaises(ValueError):
            ripple_for_api("RET-I1-1", severity=50, day=0)

    def test_severity_out_of_range_is_rejected(self):
        for bad in (0, 101, -5):
            with self.assertRaises(ValueError):
                ripple_for_api(self.good_node, severity=bad, day=0)

    def test_severity_must_be_a_number(self):
        with self.assertRaises(ValueError):
            ripple_for_api(self.good_node, severity="high", day=0)
        with self.assertRaises(ValueError):
            ripple_for_api(self.good_node, severity=True, day=0)

    def test_wrong_day_is_rejected(self):
        with self.assertRaises(ValueError):
            ripple_for_api(self.good_node, severity=50, day=45)

    def test_higher_severity_never_gives_less_impact(self):
        low = ripple_for_api(self.good_node, severity=20, day=0)
        high = ripple_for_api(self.good_node, severity=80, day=0)
        self.assertGreaterEqual(high["total_affected"], low["total_affected"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
