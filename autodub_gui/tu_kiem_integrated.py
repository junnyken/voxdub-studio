"""Explicit offline packaged diagnostic; all content is SYNTHETIC FIXTURE.

exercise() permits source preparation only. CLI never certifies source as frozen.
No speech quality, human interaction, approval or export acceptance is claimed.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import time

from .tu_kiem_quick_template import file_record, require

FLAG = '--tu-kiem-integrated'
LABEL = 'SYNTHETIC FIXTURE — diagnostic only, not source analysis or speech'


# Include every precomposed Vietnamese letter, plus printable ASCII. Probe the
# actual codepoints, not QFontDatabase's coarse writing-system declaration.
FONT_PROBE = (''.join(chr(c) for c in range(33, 127)) +
              'ÀÁÂÃÈÉÊÌÍÒÓÔÕÙÚÝàáâãèéêìíòóôõùúýĂăĐđĨĩŨũƠơƯư' +
              ''.join(chr(c) for c in range(0x1EA0, 0x1EFA)))


def font_record(font, text=FONT_PROBE):
    from PySide6.QtGui import QFontInfo, QFontMetrics, QRawFont
    raw = QRawFont.fromFont(font)
    metrics = QFontMetrics(font)
    points = sorted({ord(c) for c in text if not c.isspace()})
    missing = [f'U+{c:04X}' for c in points if not metrics.inFontUcs4(c)]
    raw_missing = [f'U+{c:04X}' for c in points if not raw.supportsCharacter(c)]
    return dict(requested_family=font.family(), resolved_family=QFontInfo(font).family(),
                raw_family=raw.familyName(), raw_valid=raw.isValid(),
                codepoints=[f'U+{c:04X}' for c in points], missing=missing,
                raw_missing=raw_missing,
                # QRawFont describes the primary face only; Qt may legitimately
                # resolve Vietnamese through fallback. Metrics checks that path.
                ok=raw.isValid() and bool(points) and not missing)


def check_fonts(app, dialog, evidence):
    """Record effective widget fonts after polish; never certify visual quality."""
    from PySide6.QtWidgets import QWidget, QLabel, QAbstractButton, QComboBox, QTextEdit, QTableWidget
    application = font_record(app.font())
    # Observe the active font only; never enumerate the system font catalogue.
    families = [application['resolved_family']] if application['resolved_family'] else []
    report = dict(families=families, family_count=len(families),
                  application=application, widgets=[],
                  visual_review='required: inspect SYNTHETIC-working.png; glyph checks are not visual acceptance')
    evidence['qt_fonts'] = report
    for widget in [dialog, *dialog.findChildren(QWidget)]:
        if not widget.isVisible():
            continue
        text = ''
        if isinstance(widget, (QLabel, QAbstractButton)):
            text = widget.text()
        elif isinstance(widget, QComboBox):
            text = widget.currentText()
        elif isinstance(widget, QTextEdit):
            text = widget.toPlainText()
        elif isinstance(widget, QTableWidget):
            items = [widget.item(r, c) for r in range(widget.rowCount()) for c in range(widget.columnCount())]
            items += [widget.horizontalHeaderItem(c) for c in range(widget.columnCount())]
            text = ''.join(item.text() for item in items if item is not None)
        entry = font_record(widget.font(), FONT_PROBE + text)
        entry.update(widget_type=type(widget).__name__, object_name=widget.objectName(), text=text)
        report['widgets'].append(entry)
    report['ok'] = bool(families) and report['application']['ok'] and bool(report['widgets']) and all(w['ok'] for w in report['widgets'])
    require(report['ok'], 'Qt font glyph support missing; inspect qt_fonts and screenshot')


def exercise(root, evidence):
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication, QFileDialog, QLabel
    from autodub import guided_script_session as S
    from autodub import guided_script_flow_tts_fit as F
    from autodub.guided_script_flow_cli import import_flow_preview
    from .guided_script_wizard import GuidedScriptWizard
    from .flow_preview_panel import FlowPreviewDialog
    from . import flow_fit_copy as C

    root = Path(root)
    evidence.update(synthetic=True, fixture_label=LABEL, human_uat_verified=False,
                    speech_status='not_evaluated', gui_interaction='automated widget handlers',
                    cancellation_scope='direct existing runner, not GUI TTS/model cancellation')
    app = QApplication.instance() or QApplication([])
    # Match normal app bootstrap without importing app/settings/providers.
    from . import theme
    from .fonts import load_app_fonts
    app.setStyle('Fusion')
    app.setStyleSheet(theme.STYLESHEET)
    evidence['app_fonts_loaded'] = load_app_fonts()
    app.setQuitOnLastWindowClosed(False)
    evidence['qt_platform'] = app.platformName()
    if getattr(sys, 'frozen', False):
        require(app.platformName() == 'windows', 'Frozen screenshot requires native Windows Qt platform')
    # Real local bytes; deliberately not a video or an ASR/model result.
    media = b'SYNTHETIC FIXTURE: not video analysis'
    (root / 'source.bin').write_bytes(media)
    digest = hashlib.sha256(media).hexdigest()
    manifest = dict(source_id='synthetic', media_sha256=digest,
        hash_status='caller_supplied_unverified', size_bytes=len(media), duration=20,
        local_ref='source.bin', rights=dict(status='declared', declarer=LABEL,
                                          declared_at='diagnostic', scope='review'))
    record = dict(record_id='synthetic', source_sha256=digest, type='transcript',
        start=0, end=3, original_text=LABEL, quality='unreviewed', engine='synthetic',
        model='none', engine_version='diagnostic', options={}, options_hash=S._hash({}))
    S.save_session(S.create_session(manifest, [record]), root, 'session.json')
    brief = dict(product_name=LABEL, category='fixture', target_audience='diagnostic',
        main_problem='fixture', key_benefits=['fixture'], proof_points=['unverified fixture'],
        campaign_goal='fixture', cta='fixture', forbidden_claims=['guaranteed cure'])
    artifact = dict(id='synthetic', sourceType='file', sourceReference='source.bin',
        status='ready', languageSourceDetected='en', analysisLanguage='vi',
        evidenceSummary=LABEL, samplingPolicyUsed='adaptive', evidenceFingerprint=None,
        userReviewNote=LABEL, beats=[dict(startS=0, endS=3, beatType='hook', evidenceStatus='ok')])
    for name, value in (('brief', brief), ('artifact', artifact)):
        (root / (name + '.json')).write_text(json.dumps(value), encoding='utf-8')
    import_flow_preview(**{key: root / name for key, name in dict(
        session='session.json', artifact='artifact.json', source='source.bin',
        brief='brief.json', output='preview.json').items()}, intent='brand_rewrite',
        attester=LABEL, note=LABEL)
    source_before = file_record(root / 'source.bin')
    owner = GuidedScriptWizard()
    owner.session = S.load_session(root, 'session.json')
    owner._read_brief = lambda: copy.deepcopy(brief)
    dialog = FlowPreviewDialog(owner)
    dialog.layout().insertWidget(0, QLabel(LABEL))
    if not getattr(sys, 'frozen', False):
        # Source preparation must never discover an installed developer model.
        dialog.fit_root = root / 'source-only-empty-installation'
        dialog.fit_root.mkdir()
    evidence['fit_installation_root'] = str(dialog.fit_root)
    evidence['native_picker_interaction'] = False
    # Only the native destination chooser is replaced; the real save button,
    # handler, validation, exclusive persistence and readback remain active.
    picker = QFileDialog.getSaveFileName
    destination = root / 'working-new.json'
    QFileDialog.getSaveFileName = lambda *a, **kw: (str(destination), '')
    errors = []
    done = threading.Event()
    cancel = threading.Event()
    worker = None
    watchdog = QTimer()
    watchdog.setSingleShot(True)
    watchdog.timeout.connect(lambda: (errors.append('GUI budget exceeded'), cancel.set(), app.quit()))
    watchdog.start(45000)

    def actions():
        nonlocal worker
        try:
            dialog.show()
            dialog.import_path(root / 'preview.json')
            require(dialog.table.rowCount() == 1, dialog.status.text())
            dialog.create_draft.click()
            require(dialog.draft is not None, 'Draft not created')
            dialog.draft_table.setCurrentCell(0, 0)
            dialog.draft_text.setPlainText('Synthetic edited content')
            dialog.apply_draft.click()
            require(len(dialog.draft['edits']) == 1, 'Edit handler did not run')
            dialog.save_draft.click()
            saved = json.loads(destination.read_text(encoding='utf-8'))
            require(saved == dialog.draft, 'Draft readback mismatch')
            require(saved['proof_status'] == 'USER_DECLARED_NOT_VERIFIED', 'Proof upgraded')
            require(not any(saved[k] for k in ('verified', 'confirmed', 'active_approval', 'export_ready')), 'Trust upgraded')
            before = destination.read_bytes()
            dialog.save_draft.click()
            require(destination.read_bytes() == before, 'Existing draft clobbered')
            evidence['draft'] = dict(readback=True, no_clobber=True, edits=len(saved['edits']),
                                     artifact=file_record(destination))
            dialog.poll_fit()
            require(not dialog.fit_measure.isEnabled() and dialog.fit_status.text() == C.CATALOG,
                    'Missing local catalog not truthful')
            report = F.probe_local_draft(dialog.draft, dialog.envelope['preview'], owner.session,
                dialog.attachment, brief, intent='brand_rewrite', line_id='line-0000',
                voice='diagnostic-unavailable', root=dialog.fit_root, timeout_s=2)
            require(report['status'] == 'not_evaluated' and 'not_installed' in report.get('error', ''),
                    'Unexpected installed engine or false measurement')
            evidence['fit'] = dict(report=report, widget_status=dialog.fit_status.text(),
                                   measure_enabled=dialog.fit_measure.isEnabled())
            require(dialog.grab().save(str(root / 'SYNTHETIC-working.png')), 'Screenshot failed')
            evidence['screenshots'] = [file_record(root / 'SYNTHETIC-working.png')]
            # Retain the screenshot even on failure, including tofu evidence.
            evidence['stage'] = 'font_glyphs'
            check_fonts(app, dialog, evidence)
            evidence['negative_blocks'] = {}
            for case in ('tamper', 'stale', 'invalid'):
                if case == 'tamper':
                    dialog.draft['lines'][0]['text'] = 'forged'
                    dialog.validate_working()
                    require(not dialog.save_draft.isEnabled(), 'Tampered draft accepted')
                elif case == 'stale':
                    owner._read_brief = lambda: dict(brief, cta='changed')
                    dialog._watch()
                    require(dialog.table.rowCount() == 0 and not dialog.save_draft.isEnabled(), 'Stale accepted')
                else:
                    (root / 'invalid.json').write_text('{', encoding='utf-8')
                    dialog.import_path(root / 'invalid.json')
                    require(dialog.table.rowCount() == 0, 'Invalid accepted')
                blocked_path = root / (case + '-must-not-save.json')
                QFileDialog.getSaveFileName = lambda *a, **kw: (str(blocked_path), '')
                dialog.save_working()  # Forced handler call must reject too.
                require(not blocked_path.exists(), 'Blocked state wrote a draft')
                evidence['negative_blocks'][case] = True
            require(file_record(root / 'source.bin') == source_before, 'Source modified')
            # Exercise cancellation of a real owned local process through the
            # production runner. This is NOT a fake speech worker or GUI fit job.
            ffmpeg = shutil.which('ffmpeg')
            require(ffmpeg is not None, 'Local ffmpeg required')
            progress = root / 'owned-progress.txt'
            argv = [ffmpeg, '-v', 'error', '-nostdin', '-re', '-f', 'lavfi',
                    '-i', 'anullsrc=r=8000:cl=mono', '-progress', str(progress), '-f', 'null', '-']
            evidence['cancellation'] = dict(argv=argv, kind='owned FFmpeg, no synthesis', status='starting')
            def run_owned():
                try:
                    F._cancelable_run(argv, input=None, timeout=8, cancel_event=cancel,
                                      stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                    errors.append('Owned process exited without cancellation')
                except ValueError as exc:
                    if str(exc) != 'local_synthesis_cancelled':
                        errors.append(str(exc))
                    else:
                        evidence['cancellation']['status'] = 'cancelled_and_reaped_by_runner'
                except Exception as exc:
                    errors.append(repr(exc))
                finally:
                    done.set()
            worker = threading.Thread(target=run_owned, name='diagnostic-owned-runner')
            worker.start()
            def poll():
                if progress.exists() and progress.stat().st_size:
                    evidence['cancellation']['progress_observed_before_cancel'] = True
                    cancel.set()
                if done.is_set():
                    app.quit()
                else:
                    QTimer.singleShot(25, poll)
            poll()
        except Exception as exc:
            errors.append(repr(exc))
            app.quit()
    try:
        QTimer.singleShot(0, actions)
        app.exec()
    finally:
        cancel.set()
        if worker is not None:
            worker.join(timeout=12)
        watchdog.stop()
        QFileDialog.getSaveFileName = picker
        dialog.watch.stop()
        dialog.fit_timer.stop()
        dialog.draft_text.setEnabled(False)
        dialog.close()
        owner.close()
        app.processEvents()
        evidence['caller_shutdown'] = dialog.fit_job is None and (worker is None or not worker.is_alive())
    require(evidence['caller_shutdown'], 'Owned caller did not stop')
    require(not errors, '; '.join(errors))
    require(done.is_set() and cancel.is_set(), 'Cancellation not exercised')
    evidence['stage'] = 'complete'


def chay(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(FLAG, action='store_true', required=True)
    parser.add_argument('--bang-chung', required=True)
    args = parser.parse_args(argv)
    root = Path(args.bang_chung).absolute()
    if not Path(args.bang_chung).is_absolute() or any(p.is_symlink() for p in (root, *root.parents)):
        return 2
    try:
        root.mkdir(exist_ok=False)
    except OSError:
        return 2
    evidence = dict(ok=False, stage='platform', frozen=bool(getattr(sys, 'frozen', False)),
        platform=sys.platform, executable=sys.executable, synthetic=True, fixture_label=LABEL,
        human_uat_verified=False, speech_status='not_evaluated',
        evidence_kind='integrated-packaged-widget-diagnostic')
    started = time.monotonic()
    try:
        require(evidence['frozen'] and sys.platform == 'win32', 'Requires frozen Windows executable; no source fallback')
        evidence['executable_record'] = file_record(sys.executable)
        def offline(event, arguments):
            if event in ('socket.connect', 'socket.getaddrinfo', 'socket.sendto'):
                raise RuntimeError('Offline integrated diagnostic: network disabled')
        sys.addaudithook(offline)
        from . import _frozen
        _frozen.init()
        exercise(root, evidence)
        evidence['ok'] = True
    except Exception as exc:
        evidence['error'] = repr(exc)
    evidence.update(exit_code=0 if evidence['ok'] else 4,
                    elapsed_seconds=round(time.monotonic()-started, 3))
    with (root / 'result.json').open('x', encoding='utf-8') as stream:
        json.dump(evidence, stream, ensure_ascii=False, indent=2)
    return evidence['exit_code']


if __name__ == '__main__':
    raise SystemExit(chay(sys.argv[1:]))
