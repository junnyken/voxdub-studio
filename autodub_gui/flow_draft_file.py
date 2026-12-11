"""Bounded, exclusive publication of a validated new draft; never replace files."""
import json
import os
import tempfile
from pathlib import Path

from autodub.guided_script_flow_cli import _object
from autodub import guided_script_session as S
from autodub.utils import save_json_atomic


def save_new_draft(payload, destination, revalidate):
    target = Path(destination).absolute()
    if any(p.is_symlink() for p in (target, *target.parents)) or os.path.lexists(target):
        raise ValueError('new destination required')
    S._tree(payload)
    encoded = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode('utf-8')
    if len(encoded) > S.MAX_BYTES:
        raise ValueError('working_draft_cap')
    # Existing atomic utility only writes our private temporary file. Publish with
    # link(), whose exclusive destination semantics also close the picker race.
    fd, name = tempfile.mkstemp(prefix='.vg7-', suffix='.json', dir=target.parent)
    os.close(fd)
    temporary = Path(name)
    published = False
    try:
        save_json_atomic(payload, str(temporary))
        if _object(temporary) != payload:
            raise ValueError('readback mismatch')
        if revalidate() != payload:
            raise ValueError('current parents changed')
        os.link(temporary, target)
        published = True
        if _object(target) != payload:
            raise ValueError('readback mismatch')
    except Exception:
        if published:
            # Remove only the inode we just published, never a replacement.
            if target.exists() and os.path.samefile(temporary, target):
                target.unlink()
        raise
    finally:
        temporary.unlink(missing_ok=True)
