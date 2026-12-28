# Quantum Pulse — MediQuantum AI

An isolated, dependency-free browser preview for the MediQuantum AI logo reveal. It does not import, mount, or replace the MediNexus application splash or any production route.

## Preview

Open `preview.html` directly in a modern browser. The preview uses browser-native ES modules, Canvas 2D, SVG, CSS, and the platform reduced-motion preference. No package installation or app route changes are needed.

Use **Choose image** to select the official MediQuantum AI logo reference. The file is held as a browser-local object URL, keeps its intrinsic aspect ratio, and is not copied, uploaded, or modified. Use Replay to see the image emerge from the quantum field.

The reference image was not included in the repository or exposed with the request attachments when this module was built. The preview intentionally does not substitute or redraw the unrelated MediNexus logo. Until a reference image is loaded, the animation reveals the MediQuantum AI wordmark and shows “Official MediQuantum AI logo asset required for final logo verification.” To auto-load a later supplied asset, place it in `assets/` and set `officialLogoAsset` in `src/animation-config.js` to its filename. The local picker also remains available.

## Module structure

- `preview.html` — independent preview and development controls
- `quantum-logo-intro.css` — preview-only UI styles
- `src/quantum-logo-intro.js` — reusable `<quantum-logo-intro>` custom element
- `src/particle-field.js` — deterministic, adaptive particle canvas and intelligence core
- `src/animation-config.js` — duration, phase timing, particle density, speed, and palette
- `src/preview.js` — preview entry point

## Motion and performance

The timeline moves through data convergence, ECG signal, elliptical quantum orbits, the Quantum Pulse Ring, convergence, logo/wordmark reveal, and a quiet end hold. Particle density adapts for narrow viewports and can be set to low power. Canvas resolution is capped at 1.5 device pixels. The element honors `prefers-reduced-motion`; the preview also has a manual reduced-motion control.

## Optional React integration

The reusable element can be placed in a React client component with:

```tsx
import "@/animations/mediquantum-logo-intro/src/quantum-logo-intro.js";

export function QuantumLogoIntro() {
  return <quantum-logo-intro logo-src="/assets/mediquantum-ai-logo.png" aria-label="MediQuantum AI logo intro" />;
}
```

Place the supplied original image at the chosen public asset path, keeping its proportions unchanged. Because this module currently lives outside the Next build graph, copy the folder under `frontend/src/animations/mediquantum-logo-intro/` before importing it from application code. No production integration was made.