"""Native UI orchestration fixtures only: no actual ASR/OCR/media accuracy proof."""
import copy
import os
import time
from threading import Event

import pytest
from PySide6.QtWidgets import QApplication, QFileDialog

from autodub import guided_script_session as S
from autodub_gui.guided_script_wizard import GuidedScriptWizard, scan_all_source
from autodub_gui import guided_script_copy as C
from tests.test_guided_script_session import session, raw, confirm, revise
from tests.test_script_template_adapter import base


@pytest.fixture(scope='module')
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def wizard(app, tmp_path):
    widget = GuidedScriptWizard(project_root=tmp_path)
    yield widget
    widget.shutdown()
    app.processEvents()
    widget.close()


def seed(widget):
    widget.session = confirm(session(text='đoạn tham khảo khác nội dung thương hiệu'))
    widget._paint_records()
    fields = dict(product_name='Acme', category='Dụng cụ', target_audience='người làm vườn',
        main_problem='khó chăm cây', key_benefits='gọn nhẹ', proof_points='',
        campaign_goal='giới thiệu', cta='Xem thêm', forbidden_claims='')
    for key, value in fields.items():
        edit = widget.brief_fields[key]
        if hasattr(edit, 'setPlainText'):
            edit.setPlainText(value)
        else:
            edit.setText(value)
    widget.generate()
    for row in range(widget.lines.rowCount()):
        widget.lines.cellWidget(row, 3).setCurrentIndex(1)
        widget.lines.cellWidget(row, 4).setCurrentIndex(1)
    widget.inventory_confirmed.setChecked(True)
    widget.script_reviewer.setText('Người thử')
    widget.script_note.setText('Đã rà đúng bản fixture; không là chứng minh độ chính xác')


def wait(app, widget):
    deadline = time.monotonic() + 3
    while widget._worker is not None and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(.001)
    app.processEvents()
    assert widget._worker is None


def test_empty_rights_and_missing_adapter_never_run(wizard, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail('job must not start')
    monkeypatch.setattr('autodub_gui.guided_script_wizard.J.run_local_extraction', forbidden)
    wizard.start_extraction()
    assert wizard.status.text() == C.NEED_RIGHTS
    wizard.declarer.setText('Tester')
    wizard.rights_scope.setText('fixture only')
    wizard.rights.setChecked(True)
    wizard.asr.setChecked(True)
    wizard.start_extraction()
    assert wizard.status.text() == C.MISSING
    assert wizard._workroot is None


def test_revision_explicit_selection_and_history(wizard):
    wizard.session = session()
    wizard._paint_records()
    wizard.records.item(0, 5).setText('đã sửa')
    assert wizard.session['records'][0]['raw']['original_text'] == 'original words'
    assert len(wizard.session['records'][0]['revisions']) == 2
    assert not S.evidence_projection(wizard.session).records
    wizard.records.selectRow(0)
    wizard.reviewer.setText('Human')
    wizard.review_note.setText('Đối chiếu nguồn')
    wizard.confirm_selected()
    assert S.evidence_projection(wizard.session).records[0].text == 'đã sửa'
    wizard.records.item(0, 5).setText('sửa tiếp')
    assert not S.evidence_projection(wizard.session).records
    assert len(wizard.session['records'][0]['confirmations']) == 1


def test_full_raw_scan_includes_unreviewed_corrections_and_attempts():
    text = 'một hai ba bốn năm sáu bảy tám chín'
    s = revise(session(text=text), 'khác')
    script = {'lines': [{'text': 'một hai ba bốn'}, {'text': 'năm sáu bảy tám'}]}
    assert scan_all_source(script, s)['blocked']
    s, _ = S.merge_attempt(session(), [raw(text=text)], state='extracted', expected_session_hash=session()['snapshot_hash'])
    assert scan_all_source(script, s)['blocked']
    s = revise(session(), text)
    assert scan_all_source(script, s)['blocked']


def test_three_variants_review_and_every_edit_invalidates(wizard):
    seed(wizard)
    assert wizard.variants.count() == 3
    wizard.review_script()
    assert wizard.report['status'] == 'ready_for_user_review'
    wizard.approve_script()
    assert wizard.approval['status'] == 'reviewed_by_user'
    wizard.lines.item(0, 1).setText('Nội dung đổi')
    assert wizard.report is None and wizard.approval is None
    assert not wizard.inventory_confirmed.isChecked()
    wizard.approve_script()
    assert wizard.status.text() == C.NEED_REVIEW


def test_explicit_claim_inventory_and_brief_binding(wizard):
    seed(wizard)
    wizard.inventory_confirmed.setChecked(False)
    wizard.review_script()
    assert wizard.report is None
    wizard.lines.item(2, 5).setText('gọn nhẹ')
    # Explicit selected field points to user-declared fact, never semantic proof.
    combo = wizard.lines.cellWidget(2, 6)
    combo.setCurrentIndex(combo.findData('key_benefits'))
    wizard.inventory_confirmed.setChecked(True)
    wizard.review_script()
    assert wizard.report['status'] == 'ready_for_user_review'
    assert wizard.report['claims'][0]['status'] == 'USER_DECLARED_NOT_VERIFIED'
    wizard.brief_fields['product_name'].setText('Changed')
    assert wizard.report is None and wizard.approval is None


def test_import_disables_review_history_and_rejects_tamper(wizard, tmp_path, monkeypatch):
    s = confirm(revise(session()))
    S.save_session(s, tmp_path, 'session.json')
    monkeypatch.setattr(QFileDialog, 'getOpenFileName', lambda *a: (str(tmp_path / 'session.json'), ''))
    wizard.load_evidence()
    assert wizard.session['records'][0]['confirmations']
    assert not wizard.session['active_confirmations']
    assert not S.evidence_projection(wizard.session).records
    before = copy.deepcopy(wizard.session)
    (tmp_path / 'session.json').write_text('{"schema":"bad"}')
    wizard._guard(wizard.load_evidence)
    assert wizard.session == before
    assert wizard.status.text() == C.ERROR


def test_late_result_and_rerun_preserve_manual_edits(wizard):
    s = confirm(revise(session()))
    wizard.session = s
    wizard._generation = 3
    result = dict(session=session(text='rerun'), state='extracted', acquisition=None)
    wizard._extracted(2, result)
    assert wizard.session == s
    wizard._extracted(3, result)
    assert wizard.session['records'][0] == s['records'][0]
    assert wizard.session['attempts'][0]['candidates'][0]['original_text'] == 'rerun'
    assert wizard.session['active_confirmations'] == s['active_confirmations']


def test_mocked_job_partial_cancel_and_close_lifecycle(wizard, app, monkeypatch):
    started = Event()
    def job(source, root, settings, cancel, **kwargs):
        started.set()
        assert root.parent == wizard.project_root
        assert root.is_dir() and not root.is_symlink()
        if os.name != 'nt':
            assert root.stat().st_mode & 0o777 == 0o700
        else:
            # Windows tempfile directories use the parent's ACL; 0700 does
            # not establish owner-only access on Windows. Inspect the DACL.
            from tests.test_guided_script_jobs import assert_windows_directory_acl
            assert_windows_directory_acl(root)
        assert kwargs['rights']['status'] == 'declared'
        cancel.wait(2)
        return dict(session=session(), state='cancelled', acquisition=None)
    monkeypatch.setattr('autodub_gui.guided_script_wizard.J.run_local_extraction', job)
    wizard.adapters['transcript'] = object()  # state fixture, never an actual engine
    wizard.source_path.setText('/fixture/not-read.mp4')
    wizard.declarer.setText('Tester')
    wizard.rights_scope.setText('fixture')
    wizard.rights.setChecked(True)
    wizard.asr.setChecked(True)
    wizard.start_extraction()
    assert started.wait(1)
    assert wizard.is_running()
    assert wizard.defer_close()
    wait(app, wizard)
    assert wizard.job_result['state'] == 'cancelled'
    assert wizard.session['records']
    assert not S.evidence_projection(wizard.session).records


def test_mapping_lossless_overflow_and_stale_studio(wizard, tmp_path):
    seed(wizard)
    # Small explicit line edits keep real adapter limits testable.
    for row in range(wizard.lines.rowCount()):
        wizard.lines.item(row, 1).setText('Acme')
        wizard.lines.cellWidget(row, 2).setValue(.5)
    wizard.inventory_confirmed.setChecked(True)
    wizard.review_script()
    wizard.approve_script()
    project = base(tmp_path)
    wizard.base_project_provider = lambda: (project, tmp_path)
    wizard.refresh_mapping()
    for row in range(wizard.mapping_table.rowCount()):
        combo = wizard.mapping_table.cellWidget(row, 1)
        combo.setCurrentIndex(combo.findData('title' if row == 0 else 'cta'))
    received = []
    wizard.handoff_ready.connect(received.append)
    wizard.handoff()
    assert len(received) == 1
    mapping = received[0]['mapping_manifest']['mapping']
    assert sorted(i for indices in mapping.values() for i in indices) == list(range(wizard.lines.rowCount()))
    assert received[0]['session_hash'] == wizard.session['snapshot_hash']
    project['duration_seconds'] = 1
    wizard.handoff()
    assert len(received) == 1 and 'Studio đã đổi' in wizard.status.text()
    wizard.refresh_mapping()
    for row in range(wizard.mapping_table.rowCount()):
        combo = wizard.mapping_table.cellWidget(row, 1)
        combo.setCurrentIndex(combo.findData('title' if row == 0 else 'cta'))
    wizard.handoff()
    assert len(received) == 1 and 'Không vừa' in wizard.status.text()


def test_edited_unreferenced_record_still_requires_confirmation(wizard):
    seed(wizard)
    extra = raw(rid='extra', text='nội dung chưa rà khác')
    wizard.session, _ = S.merge_attempt(wizard.session, [extra], state='extracted',
        expected_session_hash=wizard.session['snapshot_hash'])
    revision = wizard.session['records'][-1]['revisions'][-1]
    wizard.session = S.revise_record(wizard.session, 'extra', 'đã sửa nhưng chưa xác nhận',
        expected_revision=revision['revision'], expected_hash=revision['hash'])
    wizard.review_script()
    assert wizard.report is None
    assert 'dòng đã sửa chưa xác nhận' in wizard.status.text()


def test_raw_copy_blocks_even_when_projection_uses_other_record(wizard):
    seed(wizard)
    text = 'một hai ba bốn năm sáu bảy tám'
    wizard.session, _ = S.merge_attempt(wizard.session, [raw(rid='unreviewed', text=text)],
        state='extracted', expected_session_hash=wizard.session['snapshot_hash'])
    wizard.lines.item(0, 1).setText(text)
    wizard.inventory_confirmed.setChecked(True)
    wizard.review_script()
    assert wizard.report is None
    assert 'Trùng ít nhất 8 từ' in wizard.review_info.text()


def test_full_draft_roundtrip_all_forms(wizard, tmp_path):
    from autodub import guided_script_draft as D
    seed(wizard)
    wizard.records.item(0, 5).setText(' sửa nguyên văn \n')
    wizard.reviewer.setText(' người rà ')
    wizard.review_note.setText(' ghi chú ')
    wizard.lines.item(0, 1).setText(' text sửa \n')
    wizard.lines.item(0, 5).setText(' claim \n')
    wizard.variants.setCurrentIndex(1)
    wizard.lines.item(0, 1).setText('variant hai')
    wizard.variants.setCurrentIndex(0)
    assert wizard.lines.item(0, 1).text() == ' text sửa \n'
    wizard.brief_fields['product_name'].setText('')  # incomplete edit survives
    wizard.navigation.setCurrentIndex(3)
    path = tmp_path / 'full.json'
    D.save(D.seal(wizard.draft_snapshot()), path)
    original = copy.deepcopy(wizard.session['records'])
    wizard.restore_draft(D.load(path))
    assert wizard.session['records'] == original
    assert not wizard.session['active_confirmations']
    assert wizard.brief_fields['product_name'].text() == ''
    assert wizard.review_note.text() == ' ghi chú '
    assert wizard.lines.item(0, 5).text() == ' claim \n'
    assert wizard.navigation.currentIndex() == 3
    assert not wizard.rights.isChecked()
    assert wizard.approval is wizard.report is wizard._mapping_base is None
    wizard.variants.setCurrentIndex(1)
    assert wizard.lines.item(0, 1).text() == 'variant hai'


def test_resume_runner_arguments_stale_and_ocr_preservation(wizard, app, tmp_path, monkeypatch):
    wizard.source_path.setText('not-the-acquired-source.mp4')
    wizard.session = confirm(revise(session()))
    ocr = raw(rid='ocr-record', text='OCR retained')
    ocr['type'] = 'ocr'
    wizard.session, _ = S.merge_attempt(wizard.session, [ocr], state='extracted', expected_session_hash=wizard.session['snapshot_hash'])
    original = copy.deepcopy(wizard.session)
    wizard._workroot = tmp_path
    wizard.acquisition = acquisition(wizard.session)
    wizard.adapters['transcript'] = object()
    wizard.rights.setChecked(True)
    wizard.declarer.setText('Tester')
    wizard.rights_scope.setText('fixture')
    def runner(path, root, cache, settings, cancel, **kw):
        assert path == tmp_path / original['source']['local_ref']
        assert kw['expected_session_hash'] == original['snapshot_hash']
        assert kw['existing_session'] == original
        assert kw['rights'] == original['source']['rights']
        cancel.wait(1)
        return dict(state='cancelled', session=original, reason='cancelled')
    monkeypatch.setattr('autodub_gui.guided_script_wizard.Resume.run_chunked_extraction', runner)
    wizard.ocr.setChecked(True)
    wizard.resume_asr()
    assert wizard._worker is None
    wizard.ocr.setChecked(False)
    wizard.resume_asr()
    wizard.cancel_extraction()
    wait(app, wizard)
    assert wizard.session == original
    assert wizard.job_result['state'] == 'cancelled'
    wizard.session = revise(wizard.session, 'newer edit')
    current = copy.deepcopy(wizard.session)
    wizard._extracted(wizard._generation, dict(_resume=True, _expected=original['snapshot_hash'], session=original))
    assert wizard.session == current


def test_ocr_resume_uses_original_source_and_session(wizard, app, tmp_path, monkeypatch):
    wizard.session = session()
    original = copy.deepcopy(wizard.session)
    wizard._workroot = tmp_path
    wizard.acquisition = acquisition(wizard.session)
    wizard.adapters['ocr'] = object()
    wizard.rights.setChecked(True)
    wizard.declarer.setText('Tester')
    wizard.rights_scope.setText('fixture')
    def runner(path, root, cache, settings, cancel, **kw):
        assert path == tmp_path / original['source']['local_ref']
        assert kw['expected_session_hash'] == original['snapshot_hash']
        assert kw['existing_session'] == original
        return {'state': 'extracted', 'session': original, 'reused_frames': 2}
    monkeypatch.setattr('autodub.guided_ocr_resume.run_ocr_resume', runner)
    wizard.resume_ocr()
    wait(app, wizard)
    assert wizard.session == original
    assert 'OCR:' in wizard.status.text() and 'cache 2' in wizard.status.text()


def acquisition(value):
    return dict({k: value['source'][k] for k in ('local_ref', 'media_sha256', 'size_bytes', 'duration')},
                verification='bytes_copied_and_sha256_verified', width=16, height=16, fps=25)


class Player:
    def __init__(self):
        from PySide6.QtCore import QUrl
        self.url, self.positions, self.played, self.stopped = QUrl(), [], False, 0
    def source(self): return self.url
    def setSource(self, url): self.url = url
    def setPosition(self, ms): self.positions.append(ms)
    def pause(self): self.played = False
    def stop(self): self.played = False; self.stopped += 1
    def play(self): self.played = True


def finish_playback(app, wizard):
    deadline = time.monotonic() + 3
    while wizard._draft_task is not None and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(.001)
    app.processEvents()
    assert wizard._draft_task is None


def playback_fixture(wizard, tmp_path):
    import hashlib
    source = copy.deepcopy(session()['source'])
    source.update(media_sha256=hashlib.sha256(b'AAAA').hexdigest(), size_bytes=4, local_ref='private.mp4')
    first = raw()
    first['source_sha256'] = source['media_sha256']
    second = dict(first, record_id='second', start=5, end=8)
    wizard.session = S.create_session(source, [first, second])
    wizard._workroot = tmp_path
    wizard.acquisition = acquisition(wizard.session)
    path = tmp_path / 'private.mp4'
    path.write_bytes(b'AAAA')
    wizard.declarer.setText('Tester')
    wizard.rights_scope.setText('fixture')
    wizard.rights.setChecked(True)
    wizard.player = Player()
    wizard._paint_records()
    return path


def test_playback_async_hash_clamps_and_same_size_replacement_blocks(wizard, app, tmp_path):
    path = playback_fixture(wizard, tmp_path)
    wizard.seek_record(0, seconds=999999)
    finish_playback(app, wizard)
    assert wizard.player.positions == [3000]
    wizard.seek_record(0, seconds=-999)
    finish_playback(app, wizard)
    assert wizard.player.positions[-1] == 0
    assert not wizard.session['active_confirmations']
    path.write_bytes(b'BBBB')
    wizard.records.setCurrentCell(0, 0)
    wizard.play_record()
    finish_playback(app, wizard)
    assert wizard.player.positions == [3000, 0]
    assert not wizard.player.played
    assert not wizard.play_button.isEnabled()


def test_delayed_hash_queues_latest_selection_never_seeks_old_row(wizard, app, tmp_path, monkeypatch):
    from autodub import guided_script_resume as Resume
    import threading
    path = playback_fixture(wizard, tmp_path)
    original = Resume._digest
    entered, release = Event(), Event()
    calls = []
    def digest(source, cancel):
        calls.append(threading.get_ident())
        entered.set()
        assert release.wait(2)
        return original(source, cancel)
    monkeypatch.setattr(Resume, '_digest', digest)
    wizard.seek_record(0)
    assert entered.wait(1)
    wizard.seek_record(1)
    release.set()
    finish_playback(app, wizard)
    assert wizard.player.positions == [5000]
    assert len(calls) == 2
    assert all(t != threading.get_ident() for t in calls)


def test_load_and_restore_stop_playback_even_with_unchanged_forms(wizard, app, tmp_path, monkeypatch):
    from autodub import guided_script_draft as D
    playback_fixture(wizard, tmp_path)
    wizard.records.setCurrentCell(0, 0)
    wizard.play_record()
    finish_playback(app, wizard)
    assert wizard.player.played
    draft = D.seal(wizard.draft_snapshot())
    wizard.restore_draft(draft)
    assert not wizard.player.played and wizard.player.source().isEmpty()
    assert wizard._play_interval is None
    wizard.rights.setChecked(True)
    wizard.play_record()
    finish_playback(app, wizard)
    assert wizard.player.played
    S.save_session(session(), tmp_path, 'other.json')
    monkeypatch.setattr(QFileDialog, 'getOpenFileName', lambda *a: (str(tmp_path / 'other.json'), ''))
    wizard.load_evidence()
    assert not wizard.player.played and wizard.player.source().isEmpty()
    assert wizard._play_interval is None


def test_rerun_retains_bound_acquisition_for_draft_and_resume(wizard, app, tmp_path, monkeypatch):
    from autodub import guided_script_draft as D
    playback_fixture(wizard, tmp_path)
    old = copy.deepcopy(wizard.acquisition)
    newsource = dict(wizard.session['source'], local_ref='new-attempt/source.mp4')
    candidate = S.create_session(newsource, [wizard.session['records'][0]['raw']])
    new_acquisition = acquisition(candidate)
    wizard._extracted(wizard._generation, dict(session=candidate, acquisition=new_acquisition, state='extracted'))
    assert wizard.acquisition == old
    assert wizard.job_result['acquisition'] == new_acquisition
    draft = D.seal(wizard.draft_snapshot())
    wizard.restore_draft(draft)
    wizard.rights.setChecked(True)
    wizard.adapters['transcript'] = object()
    wizard.player.play()
    def runner(path, *args, **kwargs):
        assert path == tmp_path / old['local_ref']
        return dict(session=kwargs['existing_session'], state='extracted')
    monkeypatch.setattr('autodub_gui.guided_script_wizard.Resume.run_chunked_extraction', runner)
    wizard.resume_asr()
    assert not wizard.player.played and wizard.player.source().isEmpty()
    wait(app, wizard)
    wizard.acquisition['local_ref'] = new_acquisition['local_ref']
    wizard.resume_asr()
    assert wizard._worker is None


def test_async_full_draft_save_and_load(wizard, app, tmp_path, monkeypatch):
    seed(wizard)
    path = str(tmp_path / 'async.json')
    monkeypatch.setattr(QFileDialog, 'getSaveFileName', lambda *a: (path, ''))
    monkeypatch.setattr(QFileDialog, 'getOpenFileName', lambda *a: (path, ''))
    wizard.draft_io(False)
    def finish():
        deadline = time.monotonic() + 3
        while wizard._draft_task is not None and time.monotonic() < deadline:
            app.processEvents()
            time.sleep(.001)
        app.processEvents()
        assert wizard._draft_task is None
    finish()
    wizard.brief_fields['product_name'].setText('changed')
    wizard.draft_io(True)
    finish()
    assert wizard.brief_fields['product_name'].text() == 'Acme'
    assert wizard.report is wizard.approval is None
    assert not wizard.session['active_confirmations']


@pytest.mark.parametrize('change', ['stop', 'load', 'rights'])
def test_pending_hash_cannot_seek_after_reset(wizard, app, tmp_path, monkeypatch, change):
    from autodub import guided_script_resume as Resume
    playback_fixture(wizard, tmp_path)
    original = Resume._digest
    entered, release = Event(), Event()
    def digest(path, cancel):
        entered.set()
        assert release.wait(2)
        return original(path, cancel)
    monkeypatch.setattr(Resume, '_digest', digest)
    wizard.records.setCurrentCell(0, 0)
    wizard.play_record()
    assert entered.wait(1)
    if change == 'load':
        S.save_session(session(), tmp_path, 'next.json')
        monkeypatch.setattr(QFileDialog, 'getOpenFileName', lambda *a: (str(tmp_path / 'next.json'), ''))
        wizard.load_evidence()
    elif change == 'rights':
        wizard.rights.setChecked(False)
    else:
        wizard._reset_playback()
    release.set()
    finish_playback(app, wizard)
    assert not wizard.player.positions
    assert not wizard.player.played
    assert wizard.player.source().isEmpty()
