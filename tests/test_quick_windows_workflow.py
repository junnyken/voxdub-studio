"""Static CI guardrails only; no YAML dependency or Windows success claim."""
import ast
import hashlib
import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / '.github/workflows/quick-windows-verify.yml'


def test_windows_checkout_preserves_exact_quick_identity_bytes():
    from autodub import quick_template as qt

    paths = sorted((ROOT / 'templates/quick').rglob('*.json'))
    paths.append(ROOT / 'autodub/quick_template.py')
    for path in paths:
        relative = path.relative_to(ROOT).as_posix()
        attrs = subprocess.check_output(
            ['git', 'check-attr', 'text', 'eol', '--', relative], cwd=ROOT,
            text=True)
        assert f'{relative}: text: set' in attrs
        assert f'{relative}: eol: lf' in attrs
        # Exercise Git's actual checkout filters, without changing the index/tree.
        checkout = subprocess.check_output(
            ['git', '-c', 'core.autocrlf=true', 'cat-file', '--filters',
             f'HEAD:{relative}'], cwd=ROOT)
        assert checkout == path.read_bytes(), relative
        assert b'\r\n' not in checkout, relative
        if path.parent == ROOT / 'templates/quick':
            assert hashlib.sha256(checkout).hexdigest() == qt.PROFILE_HASHES[path.stem]

    for manifest_path in (ROOT / 'templates/quick/demos').rglob('manifest.json'):
        manifest = json.loads(manifest_path.read_bytes())
        for name, digest in manifest.get('files', {}).items():
            assert hashlib.sha256((manifest_path.parent / name).read_bytes()).hexdigest() == digest
    assert qt._compiler_sha256() == hashlib.sha256(paths[-1].read_bytes()).hexdigest()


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
    assert not re.search(r'Copy-Item[^\n]*Get-Command', text)
    for name in re.findall(r'tests/(test_\w+\.py)', text):
        assert (ROOT / 'tests' / name).is_file()
    assert 'pytest -q tests/' in text and 'pytest tests/ -q' not in text
    assert text.count('if: always()') == 3
    assert 'path: ci-quick/VoxDub-quick-candidate.zip' in text
    assert '!ci-quick/*.zip' in text


def test_frozen_smoke_has_real_flags_validation_and_tree_timeout():
    text = WORKFLOW.read_text(encoding='utf-8')
    smoke = text.split('      - name: Frozen QUICK smoke with owned process-tree deadline', 1)[1]
    code = smoke.split('shell: python\n        run: |\n', 1)[1].split('\n      - name:', 1)[0]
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


def test_source_playback_uses_windows_platform_separate_from_packaged_smoke():
    text = WORKFLOW.read_text(encoding='utf-8')
    source = text.split('      - name: Focused source regression ', 1)[1].split('      - name:', 1)[0]
    assert 'QT_QPA_PLATFORM: windows' in source
    assert 'offscreen' not in source
    assert 'tests/test_quick_template_page.py' in source
    assert '--junitxml=ci-quick/source-junit.xml' in source
    assert 'if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }' in source
    pytest_args = source.split('python -m pytest ', 1)[1].split('2>&1', 1)[0]
    assert not re.search(r'continue-on-error|--ignore|--deselect', source)
    assert not re.search(r'(^|\s)-[km]\s', pytest_args)
    smoke = text.split('      - name: Frozen QUICK smoke ', 1)[1].split('      - name:', 1)[0]
    assert 'QT_QPA_PLATFORM' not in smoke
    assert "'gui_playback_tested'" in smoke


def test_packaged_tools_validate_installed_sources_and_isolated_copies():
    text = WORKFLOW.read_text(encoding='utf-8')
    build = text.split('      - name: Build actual offline candidate', 1)[1].split('      - name:', 1)[0]
    for contract in (
        '$env:ChocolateyInstall', "'lib/ffmpeg/tools'", "'ffmpeg/bin'",
        '$candidates.Count -ne 1', 'Sort-Object FullName -Unique',
        '-Filter ffmpeg.exe -File -Recurse', "'ffprobe.exe'",
        '$info.FileName = $binary', "$info.ArgumentList.Add('-version')",
        '$info.WorkingDirectory = $workingDirectory',
        "$info.Environment['PATH'] = Join-Path $env:SystemRoot 'System32'",
        '$process.WaitForExit(15000)', '$process.Kill($true)',
        '$process.WaitForExit(5000)', 'Task]::WaitAll', '$process.ExitCode -ne 0',
        '$output -notmatch', '$env:RUNNER_TEMP', "-Filter '*.dll' -File",
        '-ErrorAction Stop', '$process.Dispose()',
    ):
        assert contract in build
    source = 'Test-ToolVersion (Join-Path $sourceDir'
    copied = 'Test-ToolVersion (Join-Path $destination'
    assert build.index(source) < build.index('Copy-Item -LiteralPath') < build.index(copied)
    assert build.count("foreach ($tool in @('ffmpeg', 'ffprobe'))") == 3
    assert '$isolatedCwd "ci-quick/$tool-copied-version.log"' in build
    assert not re.search(r'Get-Command|Remove-Item|Invoke-WebRequest|DownloadFile|Length\s*[<>]', build)


def test_native_acceptance_sequential_dpi_owned_tree_deadline():
    text = WORKFLOW.read_text(encoding='utf-8')
    step = text.split('      - name: Native source automated acceptance ', 1)[1].split('\n      - name:', 1)[0]
    code = step.split('run: |\n', 1)[1]
    code = '\n'.join(line[10:] for line in code.splitlines())
    ast.parse(code)
    for contract in ("for scale in ('1', '1.5', '2'):", "QT_QPA_PLATFORM='windows'",
                     'proc.wait(timeout=180)', "'taskkill.exe'", "'/T', '/F'", 'timeout=15',
                     'proc.wait(timeout=5)', 'finally:', "'-process.json'", "'timed-out'",
                     "evidence['status'] == 'passed'", "evidence['qt_platform'] == 'windows'",
                     "evidence['human_uat_verified'] is False", "evidence['packaged_gui_uat_verified'] is False"):
        assert contract in code
    assert '--diagnostic-offscreen' not in code and 'shell=True' not in code
    assert 'ThreadPool' not in code and 'continue-on-error' not in step
    upload = text.split('      - name: Upload logs and evidence including failures', 1)[1]
    assert 'if: always()' in upload and 'ci-quick/**' in upload


def test_integrated_source_allowlist_native_and_failure_evidence():
    text = WORKFLOW.read_text(encoding='utf-8')
    step = text.split('      - name: Integrated source regression ', 1)[1].split('      - name:', 1)[0]
    expected = {
        'tests/test_cli_script_flow_draft.py',
        'tests/test_cli_script_flow_review.py',
        'tests/test_guided_script_flow_review.py',
        'tests/test_cli_script_flow_fit.py',
        'tests/test_cli_script_flow_preview.py',
        'tests/test_cli_strict_quality.py',
        'tests/test_editor_navigation_bridge.py',
        'tests/test_editor_real_playback.py',
        'tests/test_exception_queue.py',
        'tests/test_final_mux_evidence.py',
        'tests/test_flow_draft_adapter.py',
        'tests/test_flow_draft_panel.py',
        'tests/test_flow_fit_controls.py',
        'tests/test_flow_preview_panel.py',
        'tests/test_guided_script_flow.py',
        'tests/test_guided_script_flow_draft.py',
        'tests/test_guided_script_flow_presentation.py',
        'tests/test_guided_script_flow_preview.py',
        'tests/test_guided_script_flow_tts_fit.py',
        'tests/test_merge_measurement.py',
        'tests/test_qapp_teardown.py',
        'tests/test_quality_exception_ui.py',
        'tests/test_quality_gate_strict.py',
        'tests/test_resume_voice_identity.py',
        'tests/test_timing_measurement_evidence.py',
    }
    assert set(re.findall(r'tests/test_\w+\.py', step)) == expected
    assert 'QT_QPA_PLATFORM: windows' in step
    assert 'timeout-minutes: 6' in step
    assert 'not frozen or human acceptance' in step
    assert '--junitxml=ci-quick/integrated-source-junit.xml' in step
    assert 'Tee-Object ci-quick/integrated-source-tests.log' in step
    assert 'if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }' in step
    assert not re.search(r'continue-on-error|--ignore|--deselect|offscreen', step)
    args = step.split('python -m pytest ', 1)[1].split('2>&1', 1)[0]
    assert not re.search(r'(^|\s)-[km]\s', args)
    assert 'Build actual offline candidate from existing spec' in text
    assert 'Frozen QUICK smoke with owned process-tree deadline' in text
    upload = text.split('      - name: Upload logs and evidence including failures', 1)[1]
    assert 'if: always()' in upload and 'ci-quick/**' in upload
