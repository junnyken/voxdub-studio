"""Minimal offline driver for the SAME installed faster-whisper engine.

The existing worker strips/rounds and resolves/falls back models. This driver
only calls the library; no copied inference algorithm or alternate engine.
"""
import importlib.metadata
import json
import platform
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.stderr.reconfigure(encoding="utf-8", errors="replace")


def send(item):
    print(json.dumps(item, ensure_ascii=False, allow_nan=False), flush=True)


def main():
    if sys.argv[1:] == ['metadata']:
        send(dict(python=platform.python_version(), **{
            name: importlib.metadata.version(name)
            for name in ('faster-whisper', 'ctranslate2', 'av', 'tokenizers')}))
        return
    if len(sys.argv) != 5 or sys.argv[1] != 'run':
        raise ValueError('invalid_worker_command')
    from faster_whisper import WhisperModel
    model = WhisperModel(sys.argv[2], device='cpu', compute_type='int8',
                         cpu_threads=int(sys.argv[4]), num_workers=1,
                         local_files_only=True)
    send({'event': 'ready'})
    segments, _ = model.transcribe(
        sys.argv[3], language=None, beam_size=5, vad_filter=False,
        word_timestamps=False, condition_on_previous_text=False)
    for segment in segments:
        send(dict(start=segment.start, end=segment.end, text=segment.text))
    send({'event': 'done'})


if __name__ == '__main__':
    main()
