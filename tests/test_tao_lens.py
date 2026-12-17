import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import tao_lens as tl


def snap(rows, **kw):
    fd, path = tempfile.mkstemp(suffix=".json")
    with os.fdopen(fd, "w") as fh:
        json.dump({"neurons": rows, **kw}, fh)
    try:
        return tl.load_snapshot(path)
    finally:
        os.unlink(path)


class TestStats(unittest.TestCase):
    def test_gini_equal_is_zero(self):
        self.assertAlmostEqual(tl.gini([10, 10, 10, 10]), 0.0)

    def test_gini_one_holder(self):
        self.assertGreater(tl.gini([0, 0, 0, 100]), 0.7)

    def test_gini_empty(self):
        self.assertEqual(tl.gini([]), 0.0)

    def test_hhi_monopoly_and_equal(self):
        self.assertAlmostEqual(tl.hhi([100]), 10000.0)
        self.assertAlmostEqual(tl.hhi([25, 25, 25, 25]), 2500.0)

    def test_top_share(self):
        self.assertAlmostEqual(tl.top_share([50, 30, 20], 1), 0.5)
        self.assertAlmostEqual(tl.top_share([], 3), 0.0)


class TestAnalyze(unittest.TestCase):
    def test_roles_and_zero_incentive(self):
        s = snap([
            {"uid": 0, "stake": 1000, "validator_permit": True, "dividends": 1.0},
            {"uid": 1, "stake": 10, "incentive": 0.6},
            {"uid": 2, "stake": 10, "incentive": 0.4},
            {"uid": 3, "stake": 10, "incentive": 0.0},
        ])
        r = tl.analyze(s)
        self.assertEqual((r["validators"], r["miners"]), (1, 3))
        self.assertEqual(r["zero_incentive_miners"], 1)
        self.assertTrue(0 <= r["health_score"] <= 100)

    def test_percent_incentive_normalised(self):
        s = snap([{"uid": 0, "stake": 5, "incentive": 60},
                  {"uid": 1, "stake": 5, "incentive": 40}])
        self.assertAlmostEqual(sum(n.incentive for n in s.neurons), 1.0)
        self.assertTrue(any("percents" in n for n in s.notes))

    def test_multi_uid_coldkey_detected(self):
        s = snap([{"uid": i, "stake": 1, "incentive": 0.25, "coldkey": "5Same"}
                  for i in range(4)])
        r = tl.analyze(s)
        self.assertEqual(r["max_uids_one_coldkey"], 4)

    def test_empty_snapshot_rejected(self):
        with self.assertRaises(ValueError):
            snap([])


class TestEmission(unittest.TestCase):
    def test_network_day_math(self):
        r = tl.emission_estimate(block_reward_tao=0.5, subnet_share=0.02)
        self.assertEqual(r["network_tao_per_day"], 3600.0)   # 0.5 * 7200
        self.assertEqual(r["subnet_tao_per_day"], 72.0)
        pools = (r["miner_pool_tao_per_day"] + r["validator_pool_tao_per_day"]
                 + r["owner_pool_tao_per_day"])
        self.assertAlmostEqual(pools, 72.0)

    def test_miner_and_burn_break_even(self):
        r = tl.emission_estimate(block_reward_tao=1.0, subnet_share=0.01,
                                 miner_incentive=0.05, registration_burn_tao=10)
        # subnet 72/day, miner pool 29.52, miner 5% = 1.476/day
        self.assertAlmostEqual(r["miner_tao_per_day"], 1.476)
        self.assertAlmostEqual(r["burn_break_even_days"], round(10 / 1.476, 1))

    def test_staker_apy(self):
        r = tl.emission_estimate(block_reward_tao=0.5, subnet_share=0.1,
                                 stake_tao=100, total_subnet_stake_tao=10_000)
        self.assertGreater(r["staker_simple_apy_pct"], 0)

    def test_bad_share_rejected(self):
        with self.assertRaises(ValueError):
            tl.emission_estimate(block_reward_tao=0.5, subnet_share=2.0)
        with self.assertRaises(ValueError):
            tl.emission_estimate(block_reward_tao=0.5, subnet_share=0.1,
                                 stake_tao=200, total_subnet_stake_tao=100)


class TestDiffAndSample(unittest.TestCase):
    def test_diff_entered_left_movers(self):
        a = snap([{"uid": 0, "stake": 10, "incentive": 0.5},
                  {"uid": 1, "stake": 10, "incentive": 0.5}])
        b = snap([{"uid": 0, "stake": 20, "incentive": 0.9},
                  {"uid": 2, "stake": 10, "incentive": 0.1}])
        d = tl.diff(a, b)
        self.assertEqual(d["entered_uids"], [2])
        self.assertEqual(d["left_uids"], [1])
        self.assertEqual(d["top_incentive_movers"][0]["uid"], 0)

    def test_sample_is_deterministic_and_analysable(self):
        s1, s2 = tl.sample_snapshot(seed=7), tl.sample_snapshot(seed=7)
        self.assertEqual(s1, s2)
        fd, path = tempfile.mkstemp(suffix=".json")
        with os.fdopen(fd, "w") as fh:
            json.dump(s1, fh)
        try:
            r = tl.analyze(tl.load_snapshot(path))
        finally:
            os.unlink(path)
        self.assertEqual(r["neurons"], 64)
        self.assertIn("SYNTHETIC", s1["note"])


if __name__ == "__main__":
    unittest.main()
