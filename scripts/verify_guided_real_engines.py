"""Actual offline VG7 pilot. Quality measurements are not human review/UAT."""
import argparse
import hashlib
import json
import os
from pathlib import Path, PureWindowsPath
import platform
import re
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from autodub import guided_script_jobs as jobs
from autodub import guided_script_session as session
from autodub.guided_script_asr import GuidedWhisperASR
from autodub.guided_script_ocr import GuidedOCRAdapter
from autodub.guided_script_resume import run_chunked_extraction
from autodub.guided_ocr_resume import run_ocr_resume
from autodub.template_media import tool_path


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def native_windows():
    return (os.name == 'nt' and sys.platform == 'win32' and
            PureWindowsPath(str(ROOT)).is_absolute() and
            PureWindowsPath(sys.executable).is_absolute())


def resolve_model(root):
    """Resolve installed HF main ref locally, including Windows non-symlink cache."""
    root = Path(root).absolute()
    if (root / 'model.bin').is_file():
        return root
    repo = root / 'models--Systran--faster-whisper-tiny'
    revision = (repo / 'refs' / 'main').read_text(encoding='utf-8').strip()
    if not re.fullmatch(r'[0-9a-f]{40}', revision):
        raise ValueError('invalid local HF revision')
    snapshot = repo / 'snapshots' / revision
    if not (snapshot / 'model.bin').is_file():
        raise FileNotFoundError('tiny snapshot missing; run explicit CI preparation')
    return snapshot


def materialize_model(snapshot, cache_root, destination):
    """Copy required inventory after checking every raw file-link hop."""
    cache_root, snapshot, destination = map(lambda p: Path(os.path.abspath(p)),
                                           (cache_root, snapshot, destination))
    repo = cache_root / 'models--Systran--faster-whisper-tiny'
    def directories(path):
        for parent in (path, *path.parents):
            if parent.is_symlink() or getattr(parent, 'is_junction', lambda: False)():
                raise ValueError('model_directory_link')
    directories(snapshot)
    directories(destination.parent)
    if snapshot.parent != repo / 'snapshots' or not re.fullmatch(r'[0-9a-f]{40}', snapshot.name):
        raise ValueError('unexpected_snapshot')
    if not snapshot.is_dir() or destination.exists() or destination.is_symlink():
        raise ValueError('fresh_destination_required')
    names = ['config.json', 'model.bin', 'tokenizer.json']
    names += [n for n in ('vocabulary.json', 'vocabulary.txt') if (snapshot / n).exists()]
    if len(names) == 3:
        raise ValueError('missing_model_vocabulary')
    deadline, total, records = time.monotonic() + 30, 0, {}
    def trace(path):
        hops = []
        for _ in range(9):
            directories(path.parent)
            if not path.is_relative_to(cache_root):
                raise ValueError('model_link_outside_cache')
            if (hops or path.parent != snapshot) and not any(
                    path.is_relative_to(root) for root in (repo / 'blobs', cache_root / 'blobs')):
                raise ValueError('unexpected_blob_path')
            info = path.lstat()
            if not stat.S_ISLNK(info.st_mode):
                if not stat.S_ISREG(info.st_mode) or info.st_size <= 0:
                    raise ValueError('model_regular_file_required')
                return path, info, hops
            if len(hops) == 8:
                raise ValueError('model_link_depth')
            raw = path.readlink()
            hops.append({'path': str(path), 'link': str(raw)})
            candidate = path.parent / raw
            directories(candidate.parent)
            path = Path(os.path.abspath(candidate))
        raise ValueError('model_link_depth')
    destination.mkdir()
    for name in names:
        source = snapshot / name
        target, original, hops = trace(source)
        # Use the same native metadata API for descriptor and path identities.
        original_identity = jobs._source_signature(path=target)
        digest = hashlib.sha256()
        with target.open('rb') as incoming, (destination / name).open('xb') as outgoing:
            if jobs._source_signature(fd=incoming.fileno()) != original_identity:
                raise ValueError('model_changed')
            while block := incoming.read(1024 * 1024):
                total += len(block)
                if total > 8 * 1024**3 or time.monotonic() > deadline:
                    raise ValueError('model_verification_budget')
                digest.update(block)
                outgoing.write(block)
            after_identity = jobs._source_signature(fd=incoming.fileno())
        copied = sha(destination / name)
        second, checked = hashlib.sha256(), 0
        with target.open('rb') as verify:
            while block := verify.read(1024 * 1024):
                checked += len(block)
                if checked > original.st_size or time.monotonic() > deadline:
                    raise ValueError('model_changed')
                second.update(block)
        source_after = second.hexdigest()
        final, current, current_hops = trace(source)
        if (original_identity != after_identity or original_identity != jobs._source_signature(path=target)
                or final != target or current_hops != hops or copied != digest.hexdigest()
                or source_after != digest.hexdigest()):
            raise ValueError('model_changed')
        records[name] = dict(source=str(source), target=str(target), hops=hops,
                             source_sha256=digest.hexdigest(), materialized_sha256=copied,
                             bytes=original.st_size)
    metadata = dict(snapshot=str(snapshot), cache_root=str(cache_root),
                    destination=str(destination), files=records)
    (destination.parent / 'model-materialization.json').write_text(
        json.dumps(metadata, indent=2), encoding='utf-8')
    return destination


def normalized(text):
    return ' '.join(re.findall(r'[^\W_]+', unicodedata.normalize('NFC', text).casefold()))


def error_rate(reference, hypothesis, words=False):
    a, b = normalized(reference), normalized(hypothesis)
    a, b = (a.split(), b.split()) if words else (list(a), list(b))
    row = list(range(len(b) + 1))
    for i, left in enumerate(a, 1):
        nxt = [i]
        for j, right in enumerate(b, 1):
            nxt.append(min(nxt[-1] + 1, row[j] + 1, row[j-1] + (left != right)))
        row = nxt
    return dict(reference=reference, hypothesis=hypothesis, edits=row[-1],
                reference_units=len(a), rate=row[-1] / len(a) if a else None,
                normalization='NFC casefold Unicode alphanumeric tokens; spaces retained for CER')


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


class Observed:
    """Count real adapter dispatches; optionally cancel on its first actual emission."""
    def __init__(self, adapter, stop=False):
        self.adapter, self.stop, self.calls, self.emissions = adapter, stop, 0, 0

    def preflight(self, settings):
        return self.adapter.preflight(settings)

    def run(self, media, settings, cancel, emit, **kwargs):
        self.calls += 1
        def receive(row):
            self.emissions += 1
            emit(row)
            if self.stop:
                cancel.set()
        return self.adapter.run(media, settings, cancel, receive, **kwargs)


def unreviewed(value):
    require(value and value['records'], 'real engine emitted no records')
    require(not value['active_confirmations'], 'unexpected confirmation')
    for record in value['records']:
        require(record['raw']['quality'] in ('unreviewed', 'noisy', 'missing') and
                not record['confirmations'] and len(record['revisions']) == 1 and
                record['revisions'][0]['corrected_text'] is None, 'automatic review detected')


def generate_ocr(root):
    from PIL import Image, ImageDraw, ImageFont
    fontpath = ROOT / 'fonts/BarlowCondensed-Regular.ttf'
    font = ImageFont.truetype(str(fontpath), 72)
    texts = ['HELLO WORLD', 'Tiếng Việt có dấu']
    for i, text in enumerate(texts):
        image = Image.new('RGB', (960, 240), 'white')
        ImageDraw.Draw(image).text((60, 65), text, fill='black', font=font)
        image.save(root / f'ocr-{i}.png')
    target = root / 'ocr.mp4'
    subprocess.run([tool_path('ffmpeg'), '-nostdin', '-v', 'error', '-framerate', '1',
                    '-i', str(root / 'ocr-%d.png'), '-c:v', 'libx264', '-pix_fmt',
                    'yuv420p', '-r', '10', '-threads', '2', str(target)],
                   check=True, timeout=30, capture_output=True)
    return target, dict(owner='project-generated text/images; no external media',
                        texts=texts, font=str(fontpath), font_sha256=sha(fontpath),
                        source_sha256=sha(target), images=[sha(root / f'ocr-{i}.png') for i in range(2)])


def pilot(output, model):
    rights = dict(status='declared', declarer='VoxDub project fixture manifest',
                  declared_at='2026-12-07', scope='owned automated local engine pilot')
    fixture = json.loads((ROOT / 'mau_kiem_chay.json').read_text(encoding='utf-8'))
    source = ROOT / 'mau_kiem_chay.mp4'
    require(sha(source) == fixture['sha256'] and source.stat().st_size == fixture['byte'],
            'independent ASR fixture manifest mismatch')
    # Persist lexical/resolved model paths before preflight can reject them.
    # Only local model inventory paths, never environment or credential values.
    cache = model.parent.parent
    model_paths = {'snapshot': str(model), 'resolved_snapshot': str(model.resolve()),
                   'expected_blobs': str(cache / 'blobs'),
                   'resolved_blobs': str((cache / 'blobs').resolve()), 'files': []}
    for path in sorted(model.iterdir()):
        model_paths['files'].append({'name': path.name, 'symlink': path.is_symlink(),
            'link': str(path.readlink()) if path.is_symlink() else None,
            'resolved': str(path.resolve()),
            'linked_parents': [str(p) for p in path.resolve().parents
                if p.is_symlink() or getattr(p, 'is_junction', lambda: False)()]})
    (output / 'model-paths.json').write_text(json.dumps(model_paths, indent=2), encoding='utf-8')
    model = materialize_model(model, ROOT / 'models/whisper', output / 'materialized-model')
    asr = Observed(GuidedWhisperASR(ROOT / '.venv-whisper' / (
        'Scripts/python.exe' if os.name == 'nt' else 'bin/python'), model,
        timeout_s=180, no_progress_s=120))
    ocr = Observed(GuidedOCRAdapter(python=ROOT / '.venv-ocr' / (
        'Scripts/python.exe' if os.name == 'nt' else 'bin/python'),
        every_s=1, max_frames=2, timeout_s=120, idle_s=60))
    evidence = dict(engine_tools={str(p): sha(p) for p in (asr.adapter.python,
        Path(ocr.adapter.python), ROOT / 'autodub/speech/guided_whisper_worker.py',
        ROOT / 'autodub/media/guided_ocr_worker.py')}, asr_manifest=fixture, asr_manifest_sha256=sha(ROOT / 'mau_kiem_chay.json'),
                    inventory=dict(asr=asr.preflight(None), ocr=ocr.preflight(None)), results={})
    # Persist inventory before inference so failed runs still have model/tool evidence.
    (output / 'inventory.json').write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding='utf-8')
    video, evidence['ocr_manifest'] = generate_ocr(output)
    for kind, original, adapter in [('transcript', source, asr), ('ocr', video, ocr)]:
        adapter.stop = True
        negative = jobs.run_local_extraction(original, output, None, threading.Event(),
            rights=rights, kinds=(kind,), adapters={kind: adapter}, expected_sha256=sha(original))
        evidence['results'][kind + '_cancel'] = negative
        require(negative['state'] == 'cancelled' and negative['partial'], 'actual partial cancellation failed')
        unreviewed(negative['session'])
        require((output / negative['raw_ref']).stat().st_size > 0, 'cancel raw journal missing')
        adapter.stop = False
        acquisition = negative['acquisition']
        acquired = output / acquisition['local_ref']
        cache = output / (kind + '-cache')
        cache.mkdir()
        def run(**extra):
            common = dict(acquisition=acquisition, rights=rights, **extra)
            if kind == 'transcript':
                return run_chunked_extraction(acquired, output, cache, None, threading.Event(),
                    adapters={kind: adapter}, chunk_seconds=30, **common)
            return run_ocr_resume(acquired, output, cache, None, threading.Event(), adapter=adapter, **common)
        first = run()
        evidence['results'][kind + '_first'] = first
        require(first['state'] == 'extracted', f'{kind} first extraction: {first["reason"]}')
        unreviewed(first['session'])
        before = (adapter.calls, adapter.emissions)
        reuse = run()
        evidence['results'][kind + '_reuse'] = reuse
        unit = 'chunks' if kind == 'transcript' else 'frames'
        require(reuse['state'] == 'extracted' and reuse['extracted_' + unit] == 0 and
                reuse['reused_' + unit] == first['extracted_' + unit] > 0 and
                before == (adapter.calls, adapter.emissions), 'cache hit performed inference')
        require(first['session']['records'] == reuse['session']['records'], 'cache changed raw records')
        evidence[kind + '_dispatches'] = dict(calls=adapter.calls, emissions=adapter.emissions,
                                              reuse_calls=adapter.calls-before[0])
        # Exercise corrections against real cached records without another inference.
        current = first['session']
        record = current['records'][0]
        revision = record['revisions'][-1]
        corrected = session.revise_record(current, record['raw']['record_id'], 'Pilot correction',
            expected_revision=revision['revision'], expected_hash=revision['hash'])
        merged = run(existing_session=corrected, expected_session_hash=corrected['snapshot_hash'])
        evidence['results'][kind + '_corrected_reuse'] = merged
        require(merged['state'] == 'extracted' and merged['session']['records'][0] == corrected['records'][0]
                and before == (adapter.calls, adapter.emissions), 'correction lost or inference repeated')
    transcript = ' '.join(r['raw']['original_text'] for r in evidence['results']['transcript_first']['session']['records'])
    quality = dict(asr_wer=error_rate(' '.join(r['loi_en'] for r in fixture['loi_thoai']), transcript, True))
    rows = evidence['results']['ocr_first']['session']['records']
    for index, name in enumerate(('ascii', 'vietnamese')):
        text = ' '.join(r['raw']['original_text'] for r in rows if index <= r['raw']['start'] < index+1)
        quality[name + '_cer'] = error_rate(evidence['ocr_manifest']['texts'][index], text)
    evidence['quality'] = quality
    # Preserve Vietnamese failures as measurements; only the basic English sentinel gates OCR.
    (output / 'pilot.json').write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding='utf-8')
    require(normalized(quality['ascii_cer']['hypothesis']).replace(' ', '') == 'helloworld',
            'actual English OCR did not recognize HELLO WORLD')
    return evidence


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--local-preparation', action='store_true')
    parser.add_argument('--output', type=Path, default=ROOT / 'tests/artifacts/guided-real-engines')
    args = parser.parse_args(argv)
    args.output.mkdir(parents=True, exist_ok=True)
    output = Path(tempfile.mkdtemp(prefix='run-', dir=args.output.absolute()))
    started = time.monotonic()
    report = dict(windows_verified=False, contract_passed=False, quality_measured=False,
                  local_preparation=args.local_preparation, platform=platform.platform(),
                  python=sys.version, executable=sys.executable, hardware=dict(cpu=platform.processor(),
                  logical_cpus=os.cpu_count(), machine=platform.machine()), budget_seconds=900,
                  limitations=['No human-heard proof; operator UAT remains.',
                               'WER/CER describe these owned fixtures only; no accuracy guarantee.',
                               'Partial cancellation stops a real adapter worker; transport tests cover process lifecycle.'], errors=[])
    try:
        report['run_sha'] = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True, timeout=10).strip()
        report['script_sha256'] = sha(__file__)
        require(native_windows() or args.local_preparation, 'native Windows required; Linux is not proof')
        os.environ.update(HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1')
        # Watchdog bounds the complete run, including hashing/setup-free preflight.
        def expired():
            report['errors'].append('900 second overall budget exceeded')
            write_report()
            if os.name == 'nt':
                subprocess.run(['taskkill', '/PID', str(os.getpid()), '/T', '/F'], timeout=10)
            os._exit(1)
        def write_report():
            report['elapsed_seconds'] = round(time.monotonic()-started, 3)
            (output / 'evidence.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
        watchdog = threading.Timer(900, expired)
        watchdog.daemon = True
        watchdog.start()
        report['tools'] = {}
        for name in ('ffmpeg', 'ffprobe'):
            path = Path(tool_path(name)).absolute()
            report['tools'][name] = dict(path=str(path), sha256=sha(path), version=subprocess.check_output(
                [str(path), '-version'], text=True, timeout=10).splitlines()[0])
        evidence = pilot(output, resolve_model(ROOT / 'models/whisper'))
        report.update(contract_passed=True, quality_measured=True, quality=evidence['quality'])
        report['windows_verified'] = native_windows() and not args.local_preparation
    except Exception as exc:
        report['errors'].append(type(exc).__name__ + ': ' + str(exc))
    finally:
        if 'watchdog' in locals():
            watchdog.cancel()
        report['elapsed_seconds'] = round(time.monotonic()-started, 3)
        report['artifact_manifest'] = {p.relative_to(output).as_posix(): sha(p) for p in output.rglob('*') if p.is_file()}
        (output / 'evidence.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(report, ensure_ascii=True, indent=2))
    return int(bool(report['errors']))


if __name__ == '__main__':
    raise SystemExit(main())
