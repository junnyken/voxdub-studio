"""Static CI guardrails only; no YAML dependency or Windows success claim."""
import ast
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / '.github/workflows/quick-windows-verify.yml'


def test_manual_readonly_nonpublishing_candidate():
    text = WORKFLOW.read_text(encoding='utf-8')
    assert text.split('on:\n', 1)[1].split('\npermissions:', 1)[0].strip() == 'workflow_dispatch: {}'
    assert 'contents: read' in text and 'contents: write' not in text
    assert "if: github.ref_type == 'branch'" in text
    assert 'runs-on: windows-latest' in text
    assert 'timeout-minutes: 40' in text
    assert 'persist-credentials: false' in text
    assert 'actions/checkout@v4' in text and 'actions/setup-python@v5' in text
    assert 'cache: pip' in text
    assert not re.search(r'secrets\.|gh release|git push|softprops/|setup_vieneu|snapshot_download', text)
    assert 'python -m PyInstaller --noconfirm --clean autodub.spec' in text
    assert 'Copy-Item (Get-Command ffprobe).Source dist/VoxDub/ffprobe.exe' in text
    for name in re.findall(r'tests/(test_\w+\.py)', text):
        assert (ROOT / 'tests' / name).is_file()
    assert 'pytest -q tests/' in text and 'pytest tests/ -q' not in text
    assert text.count('if: always()') == 3
    assert 'path: ci-quick/VoxDub-quick-candidate.zip' in text
    assert '!ci-quick/*.zip' in text


def test_frozen_smoke_has_real_flags_validation_and_tree_timeout():
    text = WORKFLOW.read_text(encoding='utf-8')
    code = text.split('shell: python\n        run: |\n', 1)[1].split('\n      - name:', 1)[0]
    code = '\n'.join(line[10:] for line in code.splitlines())
    ast.parse(code)
    for contract in ("'--tu-kiem-quick-template'", "'--bang-chung'", 'evidence.exists()',
                     'proc.wait(timeout=360)', "'taskkill.exe'", "'/T', '/F'", 'timeout=20',
                     "result['frozen'] is True", "result['platform'] == 'win32'",
                     "result['exit_code'] == 0", "result['stage'] == 'complete'",
                     'len(profiles) == 3', "'product-clean', 'service-rhythm', 'announcement-story'",
                     "'smoke-status.json'", "'timed_out'", "'windows_uat_verified'", 'finally:'):
        assert contract in code
    assert 'shell=True' not in code
