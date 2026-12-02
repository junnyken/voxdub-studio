#!/usr/bin/env bash
# Read-only compatibility checks for Windows/PyInstaller release preparation.
set -u
fail=0
check() { if "$@" >/dev/null 2>&1; then printf '[ok] %s\n' "$*"; else printf '[fail] %s\n' "$*"; fail=1; fi; }
check python3 -m py_compile autodub/cli.py autodub/preview_quality.py storyboard_renderer.py autodub_gui/storyboard_editor.py
check python3 -c 'import autodub.cli; import autodub.pipeline'
if [ -f autodub.spec ]; then printf '[ok] autodub.spec exists\n'; else printf '[fail] autodub.spec missing\n'; fail=1; fi
check python3 -c 'import ast; from pathlib import Path; tree = ast.parse(Path("autodub.spec").read_text()); entries = next(ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "hiddenimports" for t in n.targets)); assert {"autodub_gui.storyboard_editor", "storyboard_renderer"} <= set(entries); import storyboard_renderer'

printf 'Preparation only: this does not prove Windows support; run the built .exe on Windows.\n'
exit "$fail"
