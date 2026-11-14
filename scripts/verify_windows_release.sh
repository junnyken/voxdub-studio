#!/usr/bin/env bash
# Read-only compatibility checks for Windows/PyInstaller release preparation.
set -u
fail=0
check() { if "$@" >/dev/null 2>&1; then printf '[ok] %s\n' "$*"; else printf '[fail] %s\n' "$*"; fail=1; fi; }
check python3 -m py_compile autodub/cli.py autodub/preview_quality.py storyboard_renderer.py
check python3 -c 'import autodub.cli; import autodub.pipeline'
if [ -f autodub.spec ]; then printf '[ok] autodub.spec exists\n'; else printf '[fail] autodub.spec missing\n'; fail=1; fi
if grep -q 'storyboard_editor' autodub.spec 2>/dev/null; then printf '[ok] GUI storyboard editor referenced by spec\n'; else printf '[warn] GUI storyboard editor packaging entry needs review\n'; fi
printf 'Windows verification is not a substitute for running the built .exe.\n'
exit "$fail"
