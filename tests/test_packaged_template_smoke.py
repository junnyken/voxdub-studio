"""Preparation tests only; never fake a frozen Windows pass.

Real media preparation (serial, after main regression):
VOIDMIX_TEMPLATE_PREPARATION=1 pytest -q tests/test_packaged_template_smoke.py
"""
import ast
import json
import os
from pathlib import Path
import sys

import pytest

from autodub_gui import tu_kiem_template as diagnostic


def test_source_refusal_removes_stale_success(tmp_path):
    if getattr(sys, 'frozen', False):
        pytest.skip('Specifically verifies real source refusal')
    result = tmp_path / 'result.json'
    result.write_text('{"ok": true}')
    assert diagnostic.chay([diagnostic.FLAG, '--bang-chung', str(tmp_path)]) == 4
    evidence = json.loads(result.read_text())
    assert evidence['ok'] is False
    assert evidence['frozen'] is False
    assert evidence['stage'] == 'platform'
    assert 'no source fallback' in evidence['exception']
    assert not list(tmp_path.glob('*/preview.mp4'))


def test_dispatch_precedes_gui_import():
    source = (Path(diagnostic.__file__).parent / '__main__.py').read_text()
    ast.parse(source)
    assert source.index('if TEMPLATE_FLAG in sys.argv[1:]') < source.index('from autodub_gui.app import main')


@pytest.mark.skipif(os.environ.get('VOIDMIX_TEMPLATE_PREPARATION') != '1',
                    reason='Explicit serial real-media preparation only; no Windows proof')
def test_real_local_preparation(tmp_path):
    evidence = diagnostic.exercise(tmp_path)
    assert evidence['preparation_only'] is True
    assert evidence['ui_interactive'] is False
    assert len(evidence['templates']) == 3
    for item in evidence['templates']:
        assert item['result']['total_frames'] == 30
        assert item['output']['sha256'] == item['integrity_copy']['sha256']
        assert all(check['rejected'] for check in item['negatives'].values())
