import unittest

from plantwise.engine import run_mrp
from plantwise.report import record_table, row_text

from .support import START, plant


class ReportTests(unittest.TestCase):
    def test_table(self):
        lines = record_table(run_mrp(plant(), START, 4), "LID")
        self.assertEqual(lines[0], "LID (on hand 80)")
        self.assertEqual(lines[1], "             W10   W11   W12   W13")
        self.assertEqual(lines[2], "gross        210   100   100     0")

    def test_row_text(self):
        self.assertEqual(row_text([1, 0, 3]), "1,0,3")
