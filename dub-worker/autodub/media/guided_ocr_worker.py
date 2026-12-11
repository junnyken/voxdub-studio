"""Private offline RapidOCR JSONL driver; no autodub imports or setup."""
import argparse
import hashlib
import importlib.util
from importlib.metadata import version
import json
from pathlib import Path
import sys


def send(value):
    print(json.dumps(value, ensure_ascii=False, allow_nan=False), flush=True)


def inventory():
    # Audited installed implementation: model verification raises on missing files;
    # neither RapidOCR nor its ONNX session constructor downloads models.
    import yaml
    versions = {name: version(name) for name in
                ('rapidocr-onnxruntime', 'onnxruntime', 'numpy', 'Pillow', 'PyYAML')}
    if versions['rapidocr-onnxruntime'] != '1.4.4':
        raise ValueError('unaudited_rapidocr_version')
    root = Path(importlib.util.find_spec('rapidocr_onnxruntime').origin).parent
    config = root / 'config.yaml'
    if (any(p.is_symlink() for p in (config, *config.parents)) or
            not config.is_file() or config.stat().st_size > 65536):
        raise ValueError('unsafe_config')
    cfg = yaml.safe_load(config.read_text())
    files = {}
    total = 0
    for name, path in [('config', config)] + [(k.lower(), root / cfg[k]['model_path'])
                                              for k in ('Det', 'Cls', 'Rec')]:
        if any(p.is_symlink() for p in (path, *path.parents)) or not path.is_file():
            raise ValueError('unsafe_model_file')
        path.resolve().relative_to(root.resolve())
        size = path.stat().st_size
        total += size
        if not 0 < size <= 8 * 1024**3 or total > 8 * 1024**3:
            raise ValueError('model_size_limit')
        digest = hashlib.sha256()
        with path.open('rb') as stream:
            for block in iter(lambda: stream.read(1024**2), b''):
                digest.update(block)
        files[name] = dict(path=str(path.absolute()), size=size, sha256=digest.hexdigest())
    return dict(versions=versions, python=sys.version.split()[0], files=files)


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser()
    parser.add_argument('--inventory', action='store_true')
    parser.add_argument('--request')
    args = parser.parse_args()
    inv = inventory()  # No engine construction during preflight.
    if args.inventory:
        send(inv)
        return
    request = json.loads(Path(args.request).read_text(encoding='utf-8'))
    if inv != request['inventory']:
        raise ValueError('inventory_changed')
    from rapidocr_onnxruntime import RapidOCR
    paths = {k + '_model_path': inv['files'][k]['path'] for k in ('det', 'cls', 'rec')}
    engine = RapidOCR(**paths, intra_op_num_threads=2, inter_op_num_threads=2,
                      det_use_cuda=False, cls_use_cuda=False, rec_use_cuda=False,
                      det_use_dml=False, cls_use_dml=False, rec_use_dml=False,
                      text_score=0.0)
    send({'event': 'ready'})
    for frame in request['frames']:
        result, _ = engine(frame['path'])
        # Keep every engine-returned box before application trim/dedup/filter.
        for box, text, confidence in result or []:
            send(dict(event='record', frame=frame['index'], text=text,
                      bbox=box, confidence=float(confidence)))
        send(dict(event='frame', frame=frame['index'], count=len(result or [])))
    send({'event': 'done'})


if __name__ == '__main__':
    main()
