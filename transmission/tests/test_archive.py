import csv
import json
import unittest
from dataclasses import astuple
from pathlib import Path
from transmission.logger.catalog import SIGNALS, BY_KEY, decode

ROOT = Path(__file__).resolve().parents[1]


class ArchiveTests(unittest.TestCase):
    def test_public_catalog(self):
        with (ROOT / 'pids.csv').open(encoding='utf8') as source:
            rows = list(csv.reader(source))[1:]
        self.assertEqual(rows, [list(map(str, astuple(s))) for s in SIGNALS])
        self.assertTrue(all(s.cmd.startswith(('01', '22')) for s in SIGNALS))

    def test_observed_values(self):
        rows = json.loads((ROOT / 'samples/auditoria_captura.json').read_text(encoding='utf8'))
        self.assertEqual(len(rows), 21)
        self.assertEqual(sum(row['count'] for row in rows), 3823)
        for row in rows:
            signal = BY_KEY[row['module'], row['command']]
            self.assertEqual(sum(v['count'] for v in row['values']), row['count'])
            for v in row['values']:
                self.assertEqual(decode(signal, bytes.fromhex(v['raw'])), v['decoded'])
