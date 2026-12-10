# Polished v2 — đề xuất hình ảnh, chờ người dùng đánh giá

Original Pillow artwork; no downloads, stock, providers or AI imagery. Vietnamese copy is proposed fictional demo copy, not a customer claim.

- Product: warm ivory / forest green / muted gold. A dimensional serum bottle on a lit stone plinth; generous editorial type and botanical detail. Three beats: quiet ritual → material detail → invitation.
- Service: midnight blue / ivory / muted apricot. An editorial creative workspace, annotated paper studies and a finished identity composition, rather than repeating process cards. Three beats: listen → shape → connect.
- Announcement: deep wine / ivory / warm gold. Architectural arches, a lit exhibition entrance and an invitation poster. Three beats: invitation → space → date and call to action.

Each film is 10.8 seconds, three 3.6-second scenes. Headlines and scene-specific copy are baked into self-owned source artwork because the current template repeats its single text field. Fonts are existing Barlow Condensed and Merriweather assets. All essential ink stays within the central safe region; demo disclosure remains visible. Middle source clips gently move light / paper / architectural illumination, with no tracking markers. Soft original layered tonal chords use slow attack and exponential decay, with a global release.

Runtime effects are ONLY the pinned profiles' 6% still zoom, 12-frame overlaps (dissolve / slideleft / fade), original video playback and WAV → AAC. Announcement has the renderer's mandatory 8-frame opening/closing black fade; no added dead time. Lighting, shadows, detailed drawing, typography and source animation are source media, NOT template capabilities. Plans must come from the compiler and renderer must receive the exact project. No manually edited plans.

Artifacts: each profile has sources, project, rights declaration, compiled plan, MP4, extracted thumbnail, sampled frame contact sheet and SHA-256 manifest. Catalog paths are relative. Technical verification is separate from subjective approval. Visual and listening acceptance remain pending human review.

## Reproduce and inspect

```sh
# Refuses existing profile directories / catalog; use a fresh output for another run.
timeout 1200s python3 scripts/render_quick_template_demos.py generate --variant polished-v2 --output /tmp/voidmix-polished-fresh
python3 scripts/render_quick_template_demos.py verify --variant polished-v2 --deep
# Existing legacy contract remains the default:
python3 scripts/render_quick_template_demos.py verify
```

The middle animation is sampled at 15 fps and encoded at 30 fps. This is a source-media generation choice; runtime still uses its existing 30 fps video path. Static-image zoom is centered and cannot be disabled by these profiles. Disclosure placement allows for its 6% crop. Announcement's first frame is black and its final frame is fading because that pinned runtime mandates the short fades.

Each `contact-sheet.jpg` extracts actual output frames at 0, 0.27, 1.2, 3.2, 3.8, 5.4, 7.0, 7.6, 9.0, 10.5 and 10.77 seconds. Transition samples may show overlaid ink during the existing 0.4-second dissolve. That behavior belongs to the pinned profile and is not edited in these demos. No claim of aesthetic approval or human listening acceptance is made by technical verification.
