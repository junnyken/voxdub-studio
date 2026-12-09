# text-safe-v3 — three technical candidates

All three profiles are generated: product-clean, service-rhythm and announcement-story.
Each `candidate.mp4` is 1080×1920, 30 fps, 360 frames / 12 seconds, H.264 + AAC.
See each manifest.json for exact hashes, local source declarations, compiler plan,
font/tool evidence and measured audio. `catalog.json` lists the complete family.
Main generated service/announcement sequentially and deep-verified all three successfully.

Source artwork intentionally omits the baked headline/footer; product packaging
and a small honest demo label remain. The project headline/CTA are optional text
passed through the actual compiler/renderer and composited globally after scene
joins. The static source video does not demonstrate advanced source animation.
The renderer cannot generally remove text baked into user media. White outlined
project text on this pale background still needs human readability/aesthetic review.

Generation commands used for the remaining profiles (each refuses an existing
profile directory):

```
.venv-test/bin/python scripts/render_quick_template_demos.py generate --variant text-safe-v3 --profile service-rhythm
.venv-test/bin/python scripts/render_quick_template_demos.py generate --variant text-safe-v3 --profile announcement-story
```

No Windows, human listening or aesthetic acceptance is claimed. Legacy and
polished-v2 artifacts were preserved; changed renderer/generator code hashes mean
old code-hash attestations do not establish a render by current runtime code.
