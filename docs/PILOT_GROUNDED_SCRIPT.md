# STEP5 — local grounded-script pilot

Technical contract acceptance only. No accuracy, model quality, legal clearance,
ROI, human UAT or SaaS readiness claim. UI, human timing/content review and SaaS
integration remain pending.

Run sequentially from the repository root:

```bash
python3 scripts/pilot_grounded_script.py
# Or specify a fresh empty directory outside the source tree:
python3 scripts/pilot_grounded_script.py --output /tmp/voidmix-pilot-new
```

Dependencies: Python 3, Pillow, local FFmpeg/ffprobe with libx264 and the renderer's
existing font dependencies. No download, ASR/OCR inference, external models or
paid AI. Output defaults to a fresh temporary directory and is retained for main
review; remove that directory after review. Source-tree output and nonempty
output directories are rejected. Asset generation has a 20-second timeout;
render has a 60-second total/30-second stage budget, 1-second 1080×1920 timeline.
No background server, CI, production operation, commit or push.

## Fixtures and boundaries

Three original generated assets: a blue-card PNG, a 1-second mono 16-bit PCM
WAV signal, and a 1-second MOV made from that image and PCM. The caller explicitly
authorized generated content. Ownership/consent entries are fixture declarations,
not independently verified rights. The WAV is a square-wave signal, **not speech**.
The MOV is a media fixture, not a recording of the supplied words.

`TRUTH` holds an independently authored transcript, source role sequence and
image lettering, written before execution rather than inferred from analyzer or
generator results. Evidence records deliberately supply that transcript/lettering.
No extraction accuracy or role-classification accuracy is measured. In particular,
`supplied_clear_speech_contract_only` tests caller-reviewed transcript handling;
**an actual clear-speech audio trial remains unimplemented**. Roles are fixture
annotations, not measured predictions. This limitation prevents treating a
synthetic PCM success as evidence of speech understanding.

Every review approval uses `TEST_NOT_HUMAN_UAT` and explicitly says no human
watched/listened. OCR-only content has its own report and limitations, including
“OCR is not a transcript”; its readiness does not establish spoken words.

Happy path uses an explicitly authored two-line pilot script (`Meet Card Kit`,
`Explore cards`) with declared brief claim bindings. It goes through real
`build_evidence → build_review → approve_review → adapt_reviewed_script →
ts.render_project`. Exact mapping consumes both lines once and checks binding
text equality. Real media preflight, renderer output probe and output SHA-256
are retained. No adapter gate is bypassed. Per-line narration alignment is not
established; the signal audio is only a media-path check.

Separately, actual `generate_scripts` produces three variants. The first variant
is preserved through `compress_script`/`build_storyboard`; a 1-second limit blocks
it without omission/truncation. Its reviewed exact lines are also offered to the
adapter with a 15-second declared duration. The combined title exceeds the slot
limit. Required action: manually author shorter wording, enumerate claims and
review again; this is not an automatically successful generator-to-render path.
The smoke inventory is explicitly empty for this mechanical mapping attempt and
does not assert exhaustive semantic claim review.

## Main follow-up: actual offline speech inference

Main ran Whisper tiny CPU/int8 local-files-only on project-owned
`mau_kiem_chay.mp4`, verified SHA256 against checked-in manifest. Independent
reference is8 authored English sentences/90 word tokens; actual ASR8segments,
92tokens, edit distance19, **WER21.11%**,5.32s. Normalization word-token/casefold,
punctuation ignored. Output `/tmp/voidmix-grounded-speech-3tywv6qq/`.

This is espeak synthetic speech, not human recording; one fixture does not establish
market accuracy, OCR or narrative understanding. No invented pass threshold. ASR
output remains **unreviewed**, not automatically useful reviewed evidence. Needs
human correction before claims/content generation. SaaS/provider not called.

## Actual execution

Final script run: `python3 scripts/pilot_grounded_script.py`, exit **0**.
Artifacts: `/tmp/voidmix-grounded-pilot-itrc1u50/` (local, temporary).
The initial `python` command failed because that executable is unavailable;
`python3` was used successfully. The final script is 184 lines.

| Case | Expected | Actual |
| --- | --- | --- |
| Supplied caller-reviewed transcript | ready for user review | matched |
| OCR-only supplied lettering | ready, spoken words missing | matched |
| Missing content | blocked | matched |
| Noisy content | blocked | matched |
| Unknown source without evidence | blocked | matched |
| Wrong claim binding | blocked | matched |
| Literal eight-word copy | blocked | matched |
| Stale approval | rejected | `blocked, tampered or stale review` |
| Mapping overflow | rejected | `TEXT_OVERFLOW` |

All nine expected outcomes matched. `pilot.json` records expected/actual results
and actual error strings; per-case reports retain detailed errors and warnings.
`inputs.json`, `approval.json`, `adapted.json`, `generator_smoke.json`, and
`render.json` preserve inputs, provenance, exact mapping and actual probe output.

Real render: `ready_for_review`, **1080×1920, 30 frames, 1 second**, still requiring
human review. Output `pilot.mp4` SHA-256:

```text
290711e0ed2656abbe29d60a7a386f4d8347a619197c383afbebd2e80feabad8
```

Generator mapping actually failed with:
`TEXT_OVERFLOW at $.bindings.title: Shorten text; actual wrapped width remains a T2 check`.
The storyboard/short-script smoke both remained blocked, original lines intact.

Main ran focused pilot and all related source/review/adapter tests:
**101 passed**, exit0 (5.82s). This is mechanical pipeline evidence only;
full regression pending and actual speech extraction/human UAT still unverified.
Focused pilot can be rerun with:

```bash
python3 -m pytest -q tests/test_grounded_script_pilot.py
```

The test uses real tools and a temporary directory, verifies gate outcomes,
output dimensions/hash, OCR limitations, no human/extraction claims and preserved
generator lines. Missing tools cause a skip, not a simulated pass.
