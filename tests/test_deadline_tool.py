"""
5 unit tests for the deadline tool (Part F, item 3).

Run from the project folder:
    python -m unittest discover tests -v
"""

import os
import sys
import unittest

# let the test find src/deadline_tool.py
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))

from deadline_tool import calculate_deadline


class TestDeadlineTool(unittest.TestCase):

    def test_1_reg_e_normal(self):
        # Mon 2 Mar 2026 + 10 business days, two weekends skipped -> Mon 16 Mar
        result = calculate_deadline("Reg E", "2026-03-02", new_account=False)
        self.assertEqual(result["due_date"], "2026-03-16")
        self.assertEqual(result["paragraph"], "12 CFR 1005.11(c)(1)")
        self.assertEqual(len(result["weekend_days_skipped"]), 4)

    def test_2_reg_e_reported_on_weekend(self):
        # Reported Sat 7 Mar 2026. Sunday is skipped, counting starts Mon 9 Mar -> Fri 20 Mar
        result = calculate_deadline("Reg E", "2026-03-07", new_account=False)
        self.assertEqual(result["due_date"], "2026-03-20")

    def test_3_reg_e_crosses_holiday(self):
        # Mon 9 Feb 2026 + 10 business days. Washington's Birthday (Mon 16 Feb) is skipped -> Tue 24 Feb
        result = calculate_deadline("Reg E", "2026-02-09", new_account=False)
        self.assertEqual(result["due_date"], "2026-02-24")
        self.assertEqual(len(result["holidays_skipped"]), 1)
        self.assertTrue(result["holidays_skipped"][0].startswith("2026-02-16"))

    def test_4_reg_e_new_account(self):
        # Same start as test 1, but new account -> 20 business days -> Mon 30 Mar
        result = calculate_deadline("Reg E", "2026-03-02", new_account=True)
        self.assertEqual(result["due_date"], "2026-03-30")
        self.assertEqual(result["days_allowed"], 20)
        self.assertEqual(result["paragraph"], "12 CFR 1005.11(c)(3)(i)")

    def test_5_reg_z_lands_on_weekend(self):
        # Fri 6 Feb 2026 + 30 calendar days = Sun 8 Mar -> moved to Mon 9 Mar
        # (error date of real row: complaint 19880452)
        result = calculate_deadline("Reg Z", "2026-02-06", new_account=False)
        self.assertEqual(result["due_date"], "2026-03-09")
        self.assertEqual(result["day_type"], "calendar days")
        self.assertEqual(result["weekend_days_skipped"], ["2026-03-08"])


if __name__ == "__main__":
    unittest.main()
