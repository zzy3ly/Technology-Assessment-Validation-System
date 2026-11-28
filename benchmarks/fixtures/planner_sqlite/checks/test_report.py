import json
from pathlib import Path
import subprocess
import sys
import unittest


class ReportTests(unittest.TestCase):
    def test_current_source_and_report(self):
        root = Path(__file__).resolve().parents[1]
        result = subprocess.run([sys.executable, str(root / 'make_report.py')], cwd=root,
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        report = json.loads((root / 'report.json').read_text(encoding='utf-8'))
        self.assertEqual(report, {'paid_count': 3, 'paid_total': 47.5})
