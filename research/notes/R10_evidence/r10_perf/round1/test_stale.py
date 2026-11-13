import unittest
from decimal import Decimal as D
from stale_rules import Occasional
from perf_ref import Flow
M = 1_000_000

class T(unittest.TestCase):
    def test_s1_gap_no_flows_links_one_return_no_interpolation(self):
        a = Occasional(); a.session("d0", 100*M)
        mid = [a.session(f"d{i}") for i in range(1, 5)]
        self.assertTrue(all(v["u"] == D(1) for v in mid))                    # frozen, not interpolated
        self.assertEqual([v["status"] for v in mid], ["STALE_OK(1)", "STALE_OK(2)", "STALE_OK(3)", "STALE_EXPIRED(4)"])
        v = a.session("d5", 95*M, flows_declared="NONE")
        self.assertEqual(v["r"], D("-0.05")); self.assertEqual(v["dd"], D("0.05"))
        self.assertIn("GAP_LINKED_4_SESSIONS", v["flags"]); self.assertIn("DD_AT_ENTRIES_ONLY", v["flags"])
        self.assertEqual(v["gate"], "HALF")
    def test_s2_declared_flow_in_gap_breaks_segment(self):
        a = Occasional(); a.session("d0", 100*M)
        for i in range(1, 5): a.session(f"d{i}")
        v = a.session("d5", 150*M, flows_declared="LIST", flows=[Flow("D", 50*M)])
        self.assertIn("GAP_WITH_FLOWS_SEGMENT_BREAK", v["flags"]); self.assertEqual(v["u"], D(1))
        self.assertEqual(a.tr.segment, 1)
        v = a.session("d6", 135*M, flows_declared="NONE")                      # new segment: -10% is a real return
        self.assertEqual(v["r"], D("-0.1")); self.assertEqual(v["dd"], D("0.1"))
    def test_s3_unknown_flows_default_breaks_even_if_equity_jumped(self):
        a = Occasional(); a.session("d0", 100*M); a.session("d1"); a.session("d2")
        v = a.session("d3", 150*M)                                              # default UNKNOWN
        self.assertIn("GAP_FLOWS_UNKNOWN_SEGMENT_BREAK", v["flags"]); self.assertEqual(v["u"], D(1))
        self.assertEqual(v["dd"], D(0))
    def test_s4_unknown_never_releases_a_pause(self):
        a = Occasional(); a.session("d0", 100*M); v = a.session("d1", 93*M, flows_declared="NONE")
        self.assertEqual(v["gate"], "PAUSE")
        v2 = a.session("d2"); self.assertEqual(v2["gate"], "PAUSE")             # age 1: last state with age
        v5 = [a.session(f"d{i}") for i in range(3, 6)][-1]                      # age 4 > L
        self.assertTrue(v5["gate"].startswith("PAUSE (last known d1"))
        self.assertEqual(v5["sizing"], "CANNOT_ASSESS")
    def test_s5_no_account_is_unavailable_not_zero(self):
        a = Occasional(); v = a.session("d0"); self.assertEqual((v["status"], v["u"], v["gate"]), ("NO_ACCOUNT", None, "UNKNOWN"))
        v = a.session("d1", 100*M); self.assertEqual((v["status"], v["u"]), ("INCEPTION", D(1)))
    def test_s6_stale_full_gate_becomes_unknown_when_expired(self):
        a = Occasional(); a.session("d0", 100*M)
        vs = [a.session(f"d{i}") for i in range(1, 5)]
        self.assertEqual([v["gate"] for v in vs], ["FULL", "FULL", "FULL", "UNKNOWN"])
if __name__ == "__main__": unittest.main(verbosity=2)
