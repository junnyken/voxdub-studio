"""Static packaging and navigation contracts; not Windows execution evidence."""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_template_packaging_resources_exist():
    tree = ast.parse((ROOT / 'autodub.spec').read_text())
    text = (ROOT / 'autodub.spec').read_text()
    assert '"schemas"' in text and '"templates", "original"' in text
    assert '"BarlowCondensed-Regular.ttf"' in text
    for path in ('schemas/template.v1.json', 'schemas/template-project.v1.json',
                 'templates/original/announcement.json', 'templates/original/product-focus.json',
                 'templates/original/service-steps.json', 'fonts/BarlowCondensed-Regular.ttf'):
        assert (ROOT / path).is_file(), path
    imports = next(ast.literal_eval(node.value) for node in tree.body
                   if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'hiddenimports' for t in node.targets))
    assert {'autodub.template_studio', 'autodub.template_media',
            'autodub_gui.template_studio_page', 'storyboard_renderer'} <= set(imports)


def test_pillow_is_direct_and_not_excluded():
    tree = ast.parse((ROOT / 'autodub.spec').read_text())
    analysis = next(n for n in ast.walk(tree) if isinstance(n, ast.Call)
                    and isinstance(n.func, ast.Name) and n.func.id == 'Analysis')
    excluded = ast.literal_eval(next(k.value for k in analysis.keywords if k.arg == 'excludes'))
    assert 'PIL' not in excluded
    imports = next(ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign)
                   and any(isinstance(t, ast.Name) and t.id == 'hiddenimports' for t in n.targets))
    assert {'PIL.Image', 'PIL.ImageDraw', 'PIL.ImageFont'} <= set(imports)
    assert 'Pillow>=10.4,<13' in (ROOT / 'requirements.txt').read_text()
    assert 'Pillow>=10.4,<13' in (ROOT / 'pyproject.toml').read_text()


def test_candidate_failure_reports_actual_exception():
    import importlib.util
    import subprocess
    import pytest
    spec = importlib.util.spec_from_file_location('template_gate_error_test', ROOT / 'scripts/kiem_goi_phat_hanh.py')
    import sys
    sys.path.insert(0, str(ROOT / 'scripts'))
    gate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gate)
    with pytest.raises(gate.Hong, match="No module named 'PIL'") as error:
        gate._doi_ma(subprocess.CompletedProcess([], 4),
                     {'stage': 'resources', 'exception': "No module named 'PIL'"}, 'Template Studio')
    assert 'resources' in str(error.value)
    assert 'không ghi được result.json' not in str(error.value)


def test_uat_candidate_is_retained_without_public_release():
    source = (ROOT / '.github/workflows/release.yml').read_text()
    import re
    # Bound each step independently: later evidence uploads have different policy.
    steps = re.split(r'^      - name: ', source, flags=re.MULTILINE)[1:]
    block, = [step for step in steps if step.startswith('Giữ candidate Windows cho UAT')]
    assert "if: success() && !startsWith(github.ref, 'refs/tags/v')" in block
    assert 'uses: actions/upload-artifact@v4' in block
    assert 'windows-uat-candidate-${{ github.sha }}' in block
    # Accept scalar/block-scalar paths and check entries rather than YAML layout.
    path = re.search(r'^          path: ([^\n]*)(?:\n((?:            [^\n]*\n)*))',
                     block, re.MULTILINE)
    assert path is not None
    paths = (path[2] if path[1].strip() in ('|', '>') else path[1]).split()
    assert {'VoxDub-Studio-*-win64.zip', 'VoxDub-Studio-*-win64.zip.sha256'} <= set(paths)
    assert 'if-no-files-found: error' in block
    assert 'retention-days: 7' in block
    assert 'softprops/action-gh-release' not in block
    publish, = [step for step in steps if step.startswith('Publish GitHub Release')]
    assert "if: startsWith(github.ref, 'refs/tags/v')" in publish
    assert 'uses: softprops/action-gh-release@v2' in publish


def test_native_page_is_reachable_without_sidebar_growth():
    from autodub_gui.app import PAGES, ROW_TEMPLATE_STUDIO
    entry, = [p for p in PAGES if p[0] == ROW_TEMPLATE_STUDIO]
    assert entry[5] == 'hidden'
    source = (ROOT / 'autodub_gui/app.py').read_text()
    home = (ROOT / 'autodub_gui/pages/home_page.py').read_text()
    assert 'page.template_studio_requested.connect' in source
    assert 'page = TemplateStudioPage(self.pages)' in source
    assert 'template_entry.clicked.connect(self.template_studio_requested.emit)' in home


def test_quick_native_resources_and_imports():
    source = (ROOT / 'autodub.spec').read_text()
    assert '"templates", "quick"' in source
    for name in ('quick_template', 'quick_template_project', 'quick_template_media', 'quick_template_renderer'):
        assert f'"autodub.{name}"' in source
    assert '"autodub_gui.quick_template_panel"' in source
    assert '"PySide6.QtMultimediaWidgets"' in source
    for path in ('schemas/quick-project.v1.json', 'schemas/quick-profile.v1.json',
                 'schemas/template-plan.v2.json', 'templates/quick/product-clean.json',
                 'templates/quick/demos/candidates/product-clean/candidate.mp4'):
        assert (ROOT / path).is_file()
