import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.billing import calculate_total


class BillingTests(unittest.TestCase):
    def test_quantities_and_tax(self):
        self.assertEqual(calculate_total([{'price': 10, 'quantity': 2}, {'price': 3, 'quantity': 1}], .1), 25.3)

    def test_zero_quantity(self):
        self.assertEqual(calculate_total([{'price': 19.9, 'quantity': 0}], .2), 0)

    def test_empty_order(self):
        self.assertEqual(calculate_total([], .1), 0)
