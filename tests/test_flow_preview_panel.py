import copy
import json

import pytest
from PySide6.QtWidgets import QApplication, QFileDialog
from autodub import guided_script_session as g
from autodub.cli import main
from autodub_gui.guided_script_wizard import GuidedScriptWizard
from autodub_gui.flow_preview_panel import FlowPreviewDialog
from tests.test_cli_script_flow_preview import caller
from tests.test_guided_script_flow import session, artifact
from tests.test_s3_script_generator import _brief
from tests.test_guided_script_session import confirm


@pytest.fixture
def panel(caller):
    app = QApplication.instance() or QApplication([])
    root, args = caller
    wizard = GuidedScriptWizard()
    wizard.session = g.load_session(root, 'session.json')
    wizard._read_brief = lambda: copy.deepcopy(_brief())
    dialog = FlowPreviewDialog(wizard)
    yield dialog, root, args
    dialog.watch.stop()
    dialog.close()
    wizard.close()
    app.processEvents()


@pytest.mark.parametrize('fill', [False, True])
def test_cli_handler(panel, fill):
    d, root, args = panel
    assert main(args + (['--fill-content'] if fill else [])) == 0
    d.mode.setCurrentIndex(int(fill))
    before = copy.deepcopy(d.owner.session)
    d.import_path(root / 'preview.json')
    assert d.table.rowCount() > 0, d.status.text()
    assert d.table.item(0, 4).text() == (_brief()['product_name'] if fill else '')
    assert d.owner.session == before
    d.mode.setCurrentIndex(int(not fill))
    assert d.table.rowCount() == 0


@pytest.mark.parametrize('change', ['brief', 'session', 'tamper', 'flags', 'missing', 'json', 'duplicate', 'nan', 'overflow', 'large'])
def test_clear_errors(panel, change):
    d, root, args = panel
    assert main(args) == 0
    path = root / 'preview.json'
    d.import_path(path)
    assert d.table.rowCount()
    e = json.loads(path.read_text())
    if change == 'brief':
        d.owner._read_brief = lambda: dict(_brief(), cta='changed')
        d._watch()
    elif change == 'session':
        d.owner.session = confirm(d.owner.session)
        d._watch()
    else:
        if change == 'tamper': e['preview']['slots'][0]['text'] = 'fake'
        if change == 'flags':
            e['preview']['verified'] = True
            e['preview'] = g._sealed(e['preview'], 'preview_hash')
        if change == 'missing': e['attachment'] = None
        raw = {'json': '{', 'duplicate': '{"a":1,"a":2}', 'nan': '{"a":NaN}',
               'overflow': '{"a":1e999}', 'large': ' ' * (5 * 1024 * 1024 + 1)}.get(change)
        path.write_text(raw if raw is not None else json.dumps(e))
        d.import_path(path)
    assert d.table.rowCount() == 0


def test_partial_cancel_and_legacy(panel, monkeypatch):
    d, root, args = panel
    a = json.loads((root / 'artifact.json').read_text())
    for beat in a['beats']:
        beat.update(beatType='unknown', evidenceStatus='unconfirmed')
    (root / 'artifact.json').write_text(json.dumps(a))
    assert main(args) == 0
    d.import_path(root / 'preview.json')
    assert d.table.rowCount()
    assert 'unknown_roles' in d.status.text()
    monkeypatch.setattr(QFileDialog, 'getOpenFileName', lambda *a: ('', ''))
    d.owner.session = None
    d.load_file()
    assert d.table.rowCount() == 0


def test_long_vietnamese_rows_layout_and_invalidation(panel):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from autodub_gui import theme
    d, root, args = panel
    app = QApplication.instance()
    app.setStyleSheet(theme.STYLESHEET)
    brief = dict(_brief(), product_name=('Sản phẩm tổng hợp dành cho người dùng Việt Nam, '
                                       'thông tin minh họa để kiểm tra xuống dòng. ') * 3)
    (root / 'brief.json').write_text(json.dumps(brief), encoding='utf-8')
    d.owner._read_brief = lambda: copy.deepcopy(brief)
    a = json.loads((root / 'artifact.json').read_text())
    beat = a['beats'][0]
    a['beats'] = [dict(beat, startS=i * 3, endS=(i + 1) * 3) for i in range(4)]
    (root / 'artifact.json').write_text(json.dumps(a), encoding='utf-8')
    assert main(args + ['--fill-content']) == 0
    d.mode.setCurrentIndex(1)
    d.resize(1280, 800)
    d.import_path(root / 'preview.json')
    d.show()
    app.processEvents()
    assert d.table.rowCount() == 4, d.status.text()
    assert d.table.item(0, 4).text() == brief['product_name'].strip()
    assert d.table.item(0, 5).text() == '—'
    assert 'user_brief_projection' in d.table.item(0, 5).toolTip()
    assert 'False' in d.table.item(0, 5).data(Qt.AccessibleDescriptionRole)
    assert d.table.rowHeight(0) > 80
    old_height = d.table.rowHeight(0)
    d.table.setColumnWidth(4, 260)
    app.processEvents()
    assert d.table.rowHeight(0) > old_height
    assert d.table.horizontalScrollBar().maximum() > 0
    for col in range(d.table.columnCount()):
        assert d.table.columnWidth(col) >= d.table.fontMetrics().horizontalAdvance(
            d.table.horizontalHeaderItem(col).text()) + 24
    d.check.setFocus()
    QTest.keyClick(d.check, Qt.Key_Tab)
    assert d.table.hasFocus()
    d.table.setCurrentCell(0, 4)
    QTest.keyClick(d.table, Qt.Key_Down)
    assert d.table.currentRow() == 1
    assert 'proof chưa xác minh' in d.status.text()
    # Capture-only fixture banner; never inserted into the production dialog.
    import os
    if os.environ.get('VG7_READABILITY_CAPTURE'):
        from PySide6.QtGui import QImage, QPainter, QColor
        from autodub_gui import tokens
        d.table.setColumnWidth(4, 360)
        d.table.setCurrentCell(0, 0)
        d.table.horizontalScrollBar().setValue(0)
        app.processEvents()
        app.processEvents()
        shot = d.grab()
        image = QImage(1280, shot.height() + 48, QImage.Format_ARGB32)
        image.fill(QColor(tokens.BG_APP))
        painter = QPainter(image)
        painter.setPen(QColor(tokens.WARNING))
        painter.drawText(16, 30, 'SYNTHETIC FIXTURE · Dữ liệu tổng hợp, không phải kết quả phân tích video')
        painter.drawPixmap(0, 48, shot)
        painter.end()
        assert image.save(os.environ['VG7_READABILITY_CAPTURE'])
    d.owner._read_brief = lambda: dict(brief, cta='changed')
    d._watch()
    app.processEvents()
    assert d.table.rowCount() == 0
