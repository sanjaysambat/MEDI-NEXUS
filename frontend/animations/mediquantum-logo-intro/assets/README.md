# Official MediQuantum AI logo asset

The official MediQuantum AI logo was not found in this repository or available request attachments. Add the supplied, unmodified source logo here when available:

- `mediquantum-ai-logo.svg` (preferred when it is the official vector artwork)
- `mediquantum-ai-logo.png`

Then set `officialLogoAsset` in `src/animation-config.js` to that filename (`"mediquantum-ai-logo.svg"` or `"mediquantum-ai-logo.png"`). The selected source asset loads automatically. Leaving the setting `null` avoids probing nonexistent files and keeps the missing-reference preview free of failed-asset requests.

The preview checks those exact filenames automatically, preferring SVG, and never substitutes a MediNexus logo or generated artwork. Supported local preview uploads are PNG, JPG/JPEG, WEBP, and sanitized SVG up to 5 MB.

Keep the source artwork, aspect ratio, proportions, and colors unchanged. The animation uses `object-fit: contain` and does not crop or rewrite the source logo.