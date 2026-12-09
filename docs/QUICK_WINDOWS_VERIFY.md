# Quick Studio: bounded offline Windows verification

Status: prepared entry only; **no Windows execution or packaged quick acceptance yet**.
Run on a native Windows desktop with an existing Python >=3.10 environment containing
pytest, PySide6 and project dependencies, Git, FFmpeg/ffprobe `.exe` on PATH.
No installation, build, release workflow, publication or provider call is performed.

From PowerShell, use absolute local drive paths and a NEW output directory (parent
must exist). Launch the entry belonging to the specified checkout:

```powershell
& 'C:\work\voidmix\scripts\verify_quick_studio_windows.ps1' `
  -RepositoryPath 'C:\work\voidmix' `
  -OutputPath 'C:\checks\quick-20261208-01' `
  -PythonPath 'C:\work\voidmix\.venv\Scripts\python.exe'
$LASTEXITCODE
```

Optional `-PackagedExePath 'C:\candidate\VoxDub.exe'` records its SHA256 only.
The current verified `--tu-kiem-template --bang-chung` contract exercises original
v1 templates, not quick profiles. A quick-specific entry has now been implemented in source:

```powershell
& 'C:\candidate\VoxDub.exe' --tu-kiem-quick-template --bang-chung 'C:\checks\quick-package-new'
```

It refuses non-frozen/non-Windows execution, preserves existing evidence directories,
and records runtime/resources/three-profile evidence without claiming human playback.
**The real Windows executable has not been built/run for this change.** The wrapper
above still hashes `-PackagedExePath` only; it deliberately does not auto-launch this
entry until actual bundle validation and wrapper watchdog integration are verified.
Do not substitute v1 smoke or trigger `release.yml` as part of this check. A compiler
source/PYZ identity compatibility fix is under independent test; final package evidence
must cover it.

The source gate checks native Windows Python and launch identity, captures checkout
SHA/status, entry/test/tool hashes and versions, then runs the six explicitly listed
modules sequentially. Qt uses `windows`, overriding inherited offscreen configuration
because page tests require actual playback. Deep demo decoding is enabled; regeneration
is disabled. Tests use local generated/owned fixtures; pytest temporary data and logs
stay under the new output directory. Do not supply private media or credentials.
Child Python network connections are blocked; this is an offline test guard, not an OS
sandbox. FFmpeg is used only by the selected local tests. Existing dependencies must
already be available. No environment or credentials dump is collected.

Each module has a 300-second deadline within a total 1800-second process budget;
timeouts terminate the owned Windows process tree. Commands, exact observed child exit
codes, timeout flags and UTF-8 logs are retained. `evidence.json` records source status,
JUnit counts/skips, errors and script exit status. Exit 0 means the selected source
tests completed successfully; skips are reported as `passed-with-skips`, never passes.
Exit 1 means source/preflight failure after destination creation. Exit 2 means wrapper
or launch failure; errors before evidence initialization go to stderr and may have no
JSON. Existing destinations are refused without modification. Invalid parameter binding
or a host crash may use PowerShell's own failure status; preserve console output too.
Review every skip and dirty worktree entry before attributing evidence to a candidate
commit. Logs may include local paths; keep evidence outside git. Remove only this owned
output directory after collecting evidence and confirming all processes have stopped.

## Remaining Windows and human acceptance

Use [QUICK_TEMPLATE_UAT.md](QUICK_TEMPLATE_UAT.md) for observed results; this command
cannot close that gate. Record candidate SHA, exe SHA, Windows/Qt/FFmpeg/font versions,
DPI, screenshots, probe/output hashes and exact defects for each scenario:

- Clean candidate: launch from a fresh local directory without copying user secrets;
  open all three demo videos and import owned image/clip/WAV media, including Vietnamese
  paths. Verify readable controls and crop at DPI 100%, 150%, 200%.
- Upgrade candidate: back up an owned existing draft/media set, record hashes, open it
  with the candidate, save/reopen and verify older navigation and recovery behavior.
  Preserve the backup and sources; never replace the installed app as part of this script.
- Watch actual motion and listen through a real audio device. Verify selected WAV,
  muted source audio, short/overlong audio handling, seek/play/end and review/export.
- Change crop/duration/order after preview; old export must be blocked. Close during
  work, reopen drafts and verify source hashes remain unchanged after render/export.
- Run the five novice sessions and measure the existing UAT thresholds. Optional AI
  provider/billing acceptance remains separate and untested by this offline entry.

Static tests in `tests/test_quick_windows_gate.py` validate wrapper structure and real
embedded Python hash/JUnit/no-clobber logic. They parse PowerShell only if `pwsh` already
exists; they do not execute Windows verification. Main runs pytest after the concurrent
media matrix worker finishes.
