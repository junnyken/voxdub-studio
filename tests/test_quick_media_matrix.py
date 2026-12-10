"""Real bounded synthetic matrix. Confirmed defects remain failing regressions."""
import importlib.util
from pathlib import Path
import pytest

_SPEC=importlib.util.spec_from_file_location('quick_media_matrix',Path(__file__).resolve().parents[1]/'scripts/verify_quick_media_matrix.py')
matrix=importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(matrix)

@pytest.fixture(scope='module')
def measured_matrix(request):
    selected={item.callspec.params['name'] for item in request.session.items
              if item.path == Path(__file__) and hasattr(item,'callspec')}
    return {r['name']:r for r in matrix.build_matrix(only=selected)}

@pytest.mark.parametrize('name',[
    'landscape-contain','portrait-lowres-contain','extreme-contain','cover-left',
    'video-sar','video-rotation','video-vfr','audio-quiet-short','audio-loud-exact',
    'audio-nearclip-short','audio-too-long','readability-review-stale'])
def test_real_media_contracts(measured_matrix,name):
    row=measured_matrix[name]
    assert all(row['checks'].values()), row
