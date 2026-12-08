"""Synthetic bytes/identities test intake rules; NOT media accuracy or factual UAT."""
import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location('acceptance', Path(__file__).parents[1] / 'scripts/validate_vg7_acceptance.py')
v = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v)


def fixture(root):
    data = b'SYNTHETIC TEST BYTES NOT MEDIA OR UAT EVIDENCE'
    (root / 'synthetic.bin').write_bytes(data)
    a = dict(path='synthetic.bin', sha256=hashlib.sha256(data).hexdigest())
    sha = 'a' * 40
    m = dict(schema='vg7.acceptance.v1', candidate=dict(sha=sha, zip=a.copy(), build_evidence=a.copy()),
             rights=dict(declared=True, declarer='SYNTHETIC TEST ID', date='2026-01-01', scope='generated test bytes only'),
             corpus=[], uat=[])
    for g in v.GROUPS:
        m['corpus'].append(dict(id=g, group=g, source=a.copy(), license='synthetic bytes test only',
            reference=dict(kind='ocr' if g == 'ocr' else 'transcript', asset=a.copy()), independent=True,
            candidate_sha=sha, status='passed', evidence=a.copy()))
    for case in v.CASES:
        for dpi in ((100, 150, 200) if case == 'dpi_resize' else (None,)):
            m['uat'].append(dict(case_id=case, expected='synthetic expectation', actual='synthetic observation',
                status='pass', reviewer_id='SYNTHETIC TEST ID', human=True, date='2026-01-01',
                windows='synthetic Windows declaration', dpi=dpi, input_sha256=a['sha256'],
                candidate_sha=sha, zip_sha256=a['sha256'], evidence=a.copy()))
    return m


class AcceptanceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.m = fixture(self.root)

    def test_complete_synthetic_rules_only(self):
        self.assertEqual(v.validate(self.m, self.root, True)['state'], 'ready')
        self.assertEqual(v.validate(self.m)['state'], 'pending')

    def test_pending_and_denominator(self):
        self.m['uat'][0]['status'] = 'notrun'
        self.m['corpus'][0]['status'] = 'failed'
        self.m['corpus'][1]['status'] = 'missing'
        self.m['corpus'][2]['independent'] = False
        self.m['corpus'][3]['license'] = None
        self.m['uat'][1]['human'] = False
        self.m['uat'][2]['input_sha256'] = 'f' * 64
        self.m['uat'][3]['candidate_sha'] = 'f' * 40
        r = v.validate(self.m, self.root, True)
        self.assertEqual(r['state'], 'pending')
        self.assertEqual(r['pilot_counts']['clear']['total'], 1)
        for needle in ('notrun', 'independent', 'license', 'human', 'unknown source', 'candidate mismatch'):
            self.assertTrue(any(needle in p for p in r['pending_inputs']), needle)

    def test_required_cases_groups_and_dpi(self):
        self.m['uat'] = []
        self.m['corpus'] = []
        r = v.validate(self.m)
        self.assertEqual(sum('uat.required=' in p for p in r['pending_inputs']), 18)
        self.assertEqual(sum('corpus.group=' in p for p in r['pending_inputs']), 4)

    def test_no_rights_no_read(self):
        self.m['rights']['declared'] = None
        (self.root / 'synthetic.bin').unlink()
        with self.assertRaisesRegex(ValueError, 'before any asset read'):
            v.validate(self.m, self.root, True)

    def test_tamper_missing_links_and_paths(self):
        (self.root / 'synthetic.bin').write_bytes(b'tampered')
        with self.assertRaisesRegex(ValueError, 'hash mismatch'):
            v.validate(self.m, self.root, True)
        (self.root / 'synthetic.bin').unlink()
        self.assertEqual(v.validate(self.m, self.root, True)['state'], 'pending')
        (self.root / 'synthetic.bin').symlink_to('/does-not-exist')
        with self.assertRaisesRegex(ValueError, 'symlink'):
            v.validate(self.m, self.root, True)
        for path in ('../secret', '/absolute', 'C:\\secret', 'a//b', './a'):
            with self.assertRaises(ValueError):
                v.relative(path)

    def test_strict_schema_types_and_cli(self):
        for mutate in (lambda m: m.update(extra=1), lambda m: m['uat'][0].update(date=True),
                       lambda m: m['uat'][0].update(dpi=True), lambda m: m['rights'].update(declared=1),
                       lambda m: m['corpus'][0].update(independent=1)):
            m = copy.deepcopy(self.m)
            mutate(m)
            with self.assertRaises(ValueError):
                v.validate(m)
        manifest, output = self.root / 'manifest.json', self.root / 'report.json'
        manifest.write_text(json.dumps(self.m))
        args = ['--manifest', str(manifest), '--output', str(output)]
        self.assertEqual(v.main(args), 2)
        output.unlink()
        self.assertEqual(v.main(args + ['--check-files', '--asset-root', str(self.root)]), 0)
        output.unlink()
        manifest.write_text('{"schema":1,"schema":2}')
        self.assertEqual(v.main(args), 1)
        output.unlink()
        manifest.write_bytes(b' ' * (v.MAX_JSON + 1))
        self.assertEqual(v.main(args), 1)


if __name__ == '__main__':
    unittest.main()
