# Template Studio · design architecture

Status: **T0 DELIVERED PENDING BA — NOT APPROVED**. Original static design study for
VoxDub desktop, not a browser runtime proposal for the product.

- `index.html`: desktop shell, four-step navigation, scenario selector, iframe.
- `screens/gallery.html`: three original CSS schematic cards; selection.
- `screens/slots.html`: exact required media/text slots, rights declaration, duration.
- `screens/brand.html`: optional local logo/voice and closed color/font choices.
- `screens/preview.html`: 9:16 contain storyboard illustration, scene buttons, review.
- `app.js`: shared copy, template metadata, validation, parent-owned in-memory draft,
  router and explicitly simulated state transitions. Screen HTML contains its own
  semantic heading/layout and uses the common script for controls/data.
- `design-system.css`: snapshot of colors/spacing/radii/font from
  `autodub_gui/tokens.py`. Main text TEXT_PRIMARY, supporting text TEXT_SECONDARY;
  no dependency on external assets. Illustrations are labeled CSS placeholders.

Desktop-first: 220px sidebar, dense native-style controls, restrained indigo accent,
Segoe UI system font, 4px spacing scale, 6/9/12px radii. Narrow windows stack cards
and collapse navigation into a wrap row; this is an inspection aid, not a new web stack.
9:16 media uses contain, never implicit cropping. Safe-area proposal is 8% each side;
HTML preview cannot establish renderer text metrics or Windows DPI acceptance.

Communication: iframe sends structured actions to parent via postMessage; parent
accepts only current iframe source, child accepts only parent source. Target `*` is
required for opaque file:// origins. No secrets are present or persisted. This is
not a security boundary for untrusted embeds. The trusted same-bundle shell owns
File object URLs; navigation reloads screens but preserves drafts per template.
Changing templates retains each slot draft while brand is session-shared; every
content edit invalidates review and makes a previous simulation stale. Object URLs
are revoked on replacement/removal/reset/unload; File bytes never enter web storage.
No localStorage, sessionStorage, fetch, upload, URL input or remote asset.

State selector changes presentation without deleting data or granting validity.
`ready` is the scenario name, not backend readiness. Required checks still apply.
`loading` blocks editing/navigation until explicit finish/stop; no timer/progress
percentage or worker claim. Recovery clears scenario flags, not missing fields or
failed-media flags. Direct screen opening offers a local link to the shell.

Focus: semantic buttons/labels, native file inputs, visible focus ring, polite status,
retained focused field on redraw, reduced-motion CSS. Browser keyboard/accessibility,
contrast measurements, Windows font/DPI and BA wording review remain manual gates.
Production implementation must translate approved design to existing PySide6 components.
