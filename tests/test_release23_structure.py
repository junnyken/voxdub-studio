"""Offline structural release checks: no Qt, binaries, models or network."""
import ast
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]


class Release23Structure(unittest.TestCase):
    def test_official_release_contract(self):
        workflow = (ROOT / '.github/workflows/release.yml').read_text()
        version = re.search(r'^APP_VERSION = "([^"]+)"',
                            (ROOT / 'autodub_gui/app.py').read_text(), re.M).group(1)
        self.assertEqual(version, '3.17.23')
        self.assertTrue((ROOT / f'docs/PHAT-HANH_v{version}.md').is_file())
        self.assertIn("os.environ['RELEASE_REF_NAME'] == tag", workflow)
        self.assertIn('steps.version.outputs.tag', workflow)
        self.assertNotIn('--no-test', workflow)
        self.assertNotIn('continue-on-error:', workflow)
        order = ['scripts/build_exe.py --no-zip', 'scripts/package_release_ffmpeg.ps1',
                 'scripts/verify_release_quick_smoke.py', 'Compress-Archive',
                 'kiem_chay_that.py', '--che-do sach', '--che-do nang-cap',
                 '--che-do am-tinh', 'Publish GitHub Release', 'gh release download']
        positions = [workflow.index(item) for item in order]
        self.assertEqual(positions, sorted(positions))
        self.assertIn("if: startsWith(github.ref, 'refs/tags/v')", workflow)
        self.assertIn('$actual -ne $expected', workflow)
        self.assertIn('.zip.sha256', workflow)
        self.assertIn('body_path: docs/PHAT-HANH_${{ github.ref_name }}.md', workflow)
        helper = (ROOT / 'scripts/package_release_ffmpeg.ps1').read_text()
        self.assertIn("'lib/ffmpeg/tools'", helper)
        self.assertIn('$candidates.Count -ne 1', helper)
        self.assertIn("$info.Environment['PATH'] = Join-Path $env:SystemRoot 'System32'", helper)
        self.assertIn('WaitForExit(15000)', helper)
        self.assertIn('source-version.log', helper)
        self.assertIn('copied-version.log', helper)
        self.assertNotIn('Get-Command', helper)
        smoke = (ROOT / 'scripts/verify_release_quick_smoke.py').read_text()
        ast.parse(smoke)
        self.assertIn("result['frozen'] is True", smoke)
        self.assertIn("result['platform'] == 'win32'", smoke)
        self.assertIn('proc.wait(timeout=360)', smoke)
        self.assertIn("'/T', '/F'", smoke)
        self.assertIn("result['executable']", smoke)
        self.assertIn("len(profiles) == 3", smoke)
        self.assertIn("'human_listening'", smoke)


if __name__ == '__main__':
    unittest.main()
