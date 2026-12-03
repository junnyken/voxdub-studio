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


def test_native_page_is_reachable_without_sidebar_growth():
    from autodub_gui.app import PAGES, ROW_TEMPLATE_STUDIO
    entry, = [p for p in PAGES if p[0] == ROW_TEMPLATE_STUDIO]
    assert entry[5] == 'hidden'
    source = (ROOT / 'autodub_gui/app.py').read_text()
    home = (ROOT / 'autodub_gui/pages/home_page.py').read_text()
    assert 'page.template_studio_requested.connect' in source
    assert 'page = TemplateStudioPage(self.pages)' in source
    assert 'template_entry.clicked.connect(self.template_studio_requested.emit)' in home
