# Contrast v4 — complete technical candidate set

All three profiles are generated and independently deep-verified: product-clean,
service-rhythm and announcement-story (each 360 frames / 12 seconds), pending human review.
Native gallery now selects this complete set with existing per-file hash checks.
Runtime title and CTA use white 64px type with compact padded charcoal plates.
Original self-owned text-safe-v3 sources, project, timing, audio and compiled plan
are unchanged; only runtime text appearance changes. No AI/provider/network.

Commands used to generate the remaining profiles separately:

```sh
.venv-test/bin/python scripts/render_quick_template_demos.py generate --variant contrast-v4 --profile service-rhythm
.venv-test/bin/python scripts/render_quick_template_demos.py generate --variant contrast-v4 --profile announcement-story
```

Generation refuses existing profile folders. Do not regenerate or alter old demos
or their manifests to match the new renderer. Old manifests describe historical
snapshots; listed code hashes are not a complete transitive runtime dependency
lock. Hash verification is not proof of present-renderer reproduction or human
readability acceptance. Windows/font mapping and human listening remain untested.

Measurements and ready-to-run checks: `/tmp/voidmix-quick-work/contrast-result.md`.
