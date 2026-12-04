"""Opt-in bounded real-media pilot; main runs after other test processes exit."""
import importlib.util
import json
from pathlib import Path
import shutil
import tempfile

import pytest

SPEC = importlib.util.spec_from_file_location('grounded_pilot',
    Path(__file__).resolve().parents[1] / 'scripts/pilot_grounded_script.py')
pilot = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(pilot)


def test_local_pilot_real_render_and_fail_closed():
    if not shutil.which('ffmpeg') or not shutil.which('ffprobe'):
        pytest.skip('Real ffmpeg and ffprobe required; no mocked success')
    with tempfile.TemporaryDirectory(prefix='voidmix-pilot-test-') as directory:
        root = Path(directory)
        result = pilot.run(root)
        assert result['technical_pass'], result
        assert (result['width'], result['height'], result['frames']) == (1080, 1920, 30)
        assert result['output_sha256'] == pilot.sha(root / 'pilot.mp4')
        cases = {case['case']: case for case in result['cases']}
        assert len(cases) == 9 and all(c['matched'] for c in cases.values())
        for name in ('missing', 'noisy', 'unknown_source_without_evidence',
                     'wrong_claim_binding', 'literal_copy'):
            assert cases[name]['actual'] == 'blocked' and cases[name]['errors']
        assert not result['human_watched'] and not result['extraction_measured']
        assert not result['clear_speech_audio_tested']
        assert result['reviewer'] == 'TEST_NOT_HUMAN_UAT'
        limits = json.loads((root / 'ocr_limitations.json').read_text())
        assert any('OCR is not a transcript' in note for note in limits)
        smoke = json.loads((root / 'generator_smoke.json').read_text())
        assert smoke['short']['lines'] == smoke['generated']['variants'][0]['lines']
        assert smoke['short']['status'] == smoke['storyboard']['status'] == 'blocked'
        assert 'TEXT_OVERFLOW' in smoke['mapping_result']
        with pytest.raises(ValueError, match='fresh empty'):
            pilot.run(root)


def test_source_output_is_rejected_before_writing():
    with pytest.raises(ValueError, match='outside source'):
        pilot.run(Path(__file__).resolve().parents[1] / 'pilot-forbidden-output')
