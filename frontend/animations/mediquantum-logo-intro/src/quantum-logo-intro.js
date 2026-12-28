import { animationConfig as config } from "./animation-config.js";
import { ParticleField } from "./particle-field.js";

const reducedPreference = typeof window === "undefined"
  ? { matches: false, addEventListener() {}, removeEventListener() {} }
  : window.matchMedia("(prefers-reduced-motion: reduce)");
const HTMLElementBase = globalThis.HTMLElement ?? class extends EventTarget {};
const MAX_LOGO_BYTES = 5 * 1024 * 1024;
const MAX_LOGO_PIXELS = 40_000_000;
const MISSING_LOGO_MESSAGE = "Official MediQuantum AI logo asset required for final logo verification.";
const ACCEPTED_FORMATS = new Map([
  ["png", ["image/png"]],
  ["jpg", ["image/jpeg"]],
  ["jpeg", ["image/jpeg"]],
  ["webp", ["image/webp"]],
  ["svg", ["image/svg+xml"]],
]);

export class QuantumLogoIntro extends HTMLElementBase {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this.elapsed = 0;
    this.playing = true;
    this.manualReduced = false;
    this.logoObjectUrl = null;
    this.logoRequest = 0;
    this.logoSelection = null;
    this.frameId = 0;
    this.startTime = performance.now();
  }

  connectedCallback() {
    this.render();
    this.particleField = new ParticleField(this.shadowRoot.querySelector("canvas"));
    this.bindEvents();
    this.syncMotionPreference();
    const logoSrc = this.getAttribute("logo-src");
    if (logoSrc) void this.loadLogoSource(logoSrc, "Official logo image", { isDefault: true });
    else void this.loadBundledLogo();
    this.tick = this.tick.bind(this);
    this.frameId = requestAnimationFrame(this.tick);
  }

  disconnectedCallback() {
    cancelAnimationFrame(this.frameId);
    this.particleField?.destroy();
    if (this.logoObjectUrl) URL.revokeObjectURL(this.logoObjectUrl);
    reducedPreference.removeEventListener("change", this.onPreferenceChange);
  }

  render() {
    this.shadowRoot.innerHTML = `
      <style>${this.styles()}</style>
      <section class="scene" aria-label="Quantum Pulse brand animation">
        <div class="atmosphere" aria-hidden="true"></div>
        <div class="grid" aria-hidden="true"></div>
        <div class="data-readout" aria-hidden="true"><span>PERSONAL HEALTH INTELLIGENCE</span><span>Q-PULSE / 01</span></div>
        <canvas class="particle-field" aria-hidden="true"></canvas>
        <svg class="signal" viewBox="0 0 1000 240" preserveAspectRatio="none" aria-hidden="true">
          <defs><linearGradient id="signal-gradient"><stop offset="0" stop-color="#82eaff" stop-opacity="0"/><stop offset=".22" stop-color="#82eaff"/><stop offset=".56" stop-color="#52a9ff"/><stop offset="1" stop-color="#9d9aff" stop-opacity="0"/></linearGradient></defs>
          <path class="signal-path signal-path--halo" d="M0 120H242l20-5 17 10 20-28 18 67 24-119 22 86 22-23 28 12H650l24-6 16 8 20-23 20 52 21-78 22 59 21-18 26 6H1000" />
          <path class="signal-path" d="M0 120H242l20-5 17 10 20-28 18 67 24-119 22 86 22-23 28 12H650l24-6 16 8 20-23 20 52 21-78 22 59 21-18 26 6H1000" />
        </svg>
        <div class="quantum-core" aria-hidden="true"><span></span><i></i></div>
        <div class="pulse-ring" aria-hidden="true"></div>
        <div class="orbit-system" aria-hidden="true">
          <div class="orbit orbit--one"><b></b></div>
          <div class="orbit orbit--two"><b></b></div>
          <div class="orbit orbit--three"><b></b></div>
        </div>
        <div class="brand-lockup">
          <div class="logo-stage">
            <img class="reference-logo" alt="MediQuantum AI logo reference" />
            <span class="logo-missing">${MISSING_LOGO_MESSAGE}</span>
          </div>
          <div class="brand-name" aria-label="MediQuantum AI"><span>MediQuantum</span><span class="brand-ai">AI</span></div>
          <p class="tagline">personal healthcare intelligence</p>
        </div>
        <div class="timeline" aria-hidden="true"><span class="timeline-fill"></span></div>
        <span class="phase-label" aria-live="polite">DATA CONVERGENCE</span>
      </section>`;
  }

  styles() {
    return `
      :host{display:block;position:absolute;inset:0;color:#eef7ff;font-family:Manrope,Inter,Arial,sans-serif}
      *{box-sizing:border-box}
      .scene{position:absolute;inset:0;overflow:hidden;isolation:isolate;background:${config.colors.navy};}
      .atmosphere{position:absolute;inset:-18%;background:radial-gradient(ellipse at 51% 42%,rgba(27,88,147,.22),transparent 37%),radial-gradient(ellipse at 74% 59%,rgba(61,49,121,.13),transparent 35%),radial-gradient(ellipse at 23% 68%,rgba(24,123,129,.10),transparent 34%);animation:atmosphere-breathe 9s ease-in-out infinite alternate}
      .grid{position:absolute;inset:0;opacity:.13;background-image:linear-gradient(rgba(137,188,228,.12) 1px,transparent 1px),linear-gradient(90deg,rgba(137,188,228,.12) 1px,transparent 1px);background-size:64px 64px;mask-image:radial-gradient(ellipse at center,#000 0%,transparent 69%)}
      .data-readout{position:absolute;z-index:4;top:clamp(22px,5vh,48px);left:clamp(22px,5vw,56px);right:clamp(22px,5vw,56px);display:flex;justify-content:space-between;color:rgba(190,218,240,.43);font:10px 'DM Mono',monospace;letter-spacing:.12em}
      .particle-field{position:absolute;inset:0;width:100%;height:100%;z-index:1}
      .signal{position:absolute;z-index:2;left:7%;top:34%;width:86%;height:19%;overflow:visible;opacity:0;transform:scaleX(.98);transition:opacity .7s ease}
      .signal-path{fill:none;stroke:url(#signal-gradient);stroke-width:1.45;stroke-linecap:round;stroke-linejoin:round;stroke-dasharray:1600;stroke-dashoffset:1600;filter:drop-shadow(0 0 4px rgba(104,211,255,.64))}
      .signal-path--halo{stroke:#57bfff;stroke-width:7;opacity:.11;filter:blur(5px)}
      .signal.is-visible{opacity:.82}.signal.is-visible .signal-path{animation:signal-draw 1.48s cubic-bezier(.42,0,.2,1) forwards}
      .quantum-core{position:absolute;z-index:3;left:50%;top:42%;width:36px;height:36px;transform:translate(-50%,-50%);opacity:0;transition:opacity 1s ease}
      .quantum-core span{position:absolute;inset:13px;border-radius:50%;background:#dbfbff;box-shadow:0 0 12px 3px rgba(115,225,255,.68)}
      .quantum-core i{position:absolute;inset:2px;border:1px solid rgba(124,217,255,.37);border-radius:50%;box-shadow:0 0 17px rgba(68,168,255,.22);animation:core-breathe 2.4s ease-in-out infinite}
      .quantum-core.is-visible{opacity:.9}
      .pulse-ring{position:absolute;z-index:2;left:50%;top:42%;width:44px;height:44px;border:1px solid rgba(127,225,255,.7);border-radius:50%;opacity:0;transform:translate(-50%,-50%) scale(.25)}
      .pulse-ring.fire{animation:ring-expand 1.6s cubic-bezier(.1,.75,.2,1) both}
      .orbit-system{position:absolute;z-index:2;left:50%;top:42%;width:min(44vw,520px);height:min(38vh,380px);min-width:280px;min-height:240px;transform:translate(-50%,-50%) scale(.82);opacity:0;transition:opacity 1.1s ease,transform 1.4s cubic-bezier(.2,.7,.2,1)}
      .orbit-system.is-visible{opacity:.74;transform:translate(-50%,-50%) scale(1)}
      .orbit{position:absolute;left:50%;top:50%;width:100%;height:48%;border:1px solid rgba(103,186,255,.25);border-radius:50%;transform:translate(-50%,-50%) rotate(var(--tilt));box-shadow:0 0 22px rgba(79,159,224,.055)}
      .orbit--one{--tilt:-18deg}.orbit--two{--tilt:42deg;width:78%;height:100%;border-color:rgba(107,222,218,.23)}.orbit--three{--tilt:76deg;width:62%;height:103%;border-color:rgba(160,151,255,.2)}
      .orbit b{position:absolute;left:16%;top:13%;width:5px;height:5px;border-radius:50%;background:#a0e7ff;box-shadow:0 0 12px 3px rgba(91,189,255,.7)}
      .orbit--two b{left:82%;top:65%;background:#8ae6d6;box-shadow:0 0 12px 3px rgba(94,221,207,.6)}
      .orbit--three b{left:55%;top:2%;background:#aaa2ff;box-shadow:0 0 12px 3px rgba(147,137,255,.66)}
      .orbit-system.is-visible .orbit--one{animation:orbit-turn 18s linear infinite}.orbit-system.is-visible .orbit--two{animation:orbit-turn-reverse 24s linear infinite}.orbit-system.is-visible .orbit--three{animation:orbit-turn 30s linear infinite}
      .brand-lockup{position:absolute;z-index:5;left:50%;top:42%;width:min(88vw,660px);transform:translate(-50%,-50%);display:flex;flex-direction:column;align-items:center;text-align:center}
      .logo-stage{position:relative;display:grid;place-items:center;width:min(56vw,350px);height:min(28vh,190px);min-height:108px;opacity:0;transform:translateY(7px) scale(.985);transition:opacity 1s ease,transform 1.2s cubic-bezier(.2,.7,.2,1)}
      .logo-stage.revealed{opacity:1;transform:translateY(0) scale(1)}
      .reference-logo{display:none;max-width:100%;max-height:100%;width:auto;height:auto;object-fit:contain;filter:drop-shadow(0 0 22px rgba(89,190,245,.14))}
      .reference-logo.loaded{display:block}.logo-missing{display:none;color:rgba(207,226,242,.4);font:10px 'DM Mono',monospace;letter-spacing:.09em;text-transform:uppercase}
      .logo-stage.missing .logo-missing{display:block}
      .brand-name{display:flex;gap:.34em;align-items:baseline;margin-top:10px;opacity:0;transform:translateY(8px);transition:opacity .9s ease,transform .9s cubic-bezier(.2,.7,.2,1);font-size:clamp(29px,5.2vw,54px);font-weight:600;letter-spacing:.015em;line-height:1;color:#f1f7ff;text-shadow:0 0 32px rgba(90,184,255,.12)}
      .brand-name.revealed{opacity:1;transform:translateY(0)}
      .brand-ai{font-size:.52em;font-weight:500;color:#77dcd5;letter-spacing:.18em}
      .tagline{margin:15px 0 0;opacity:0;transform:translateY(5px);transition:opacity .9s ease,transform .9s cubic-bezier(.2,.7,.2,1);font-size:clamp(10px,1.5vw,13px);font-weight:500;letter-spacing:.22em;text-transform:uppercase;color:rgba(203,222,239,.66)}
      .tagline.revealed{opacity:1;transform:translateY(0)}
      .timeline{position:absolute;z-index:5;left:50%;bottom:clamp(34px,8vh,70px);width:min(220px,36vw);height:1px;transform:translateX(-50%);background:rgba(193,223,242,.13);opacity:.55}
      .timeline-fill{display:block;width:0;height:100%;background:linear-gradient(90deg,${config.colors.teal},${config.colors.blue},${config.colors.violet});box-shadow:0 0 9px rgba(82,169,255,.55)}
      .phase-label{position:absolute;z-index:5;left:50%;bottom:clamp(45px,9vh,82px);transform:translateX(-50%);font:9px 'DM Mono',monospace;letter-spacing:.17em;color:rgba(183,215,238,.43);white-space:nowrap;transition:opacity .5s ease}
      .data-readout,.phase-label{user-select:none}
      @keyframes signal-draw{to{stroke-dashoffset:0}}
      @keyframes ring-expand{0%{opacity:0;transform:translate(-50%,-50%) scale(.25)}18%{opacity:.58}100%{opacity:0;transform:translate(-50%,-50%) scale(13)}}
      @keyframes core-breathe{0%,100%{transform:scale(.8);opacity:.5}50%{transform:scale(1.18);opacity:.95}}
      @keyframes orbit-turn{to{transform:translate(-50%,-50%) rotate(calc(var(--tilt) + 360deg))}}
      @keyframes orbit-turn-reverse{to{transform:translate(-50%,-50%) rotate(calc(var(--tilt) - 360deg))}}
      @keyframes atmosphere-breathe{from{transform:scale(1);opacity:.7}to{transform:scale(1.055);opacity:1}}
      @media(max-width:640px){.data-readout{font-size:8px}.grid{background-size:48px 48px}.signal{left:-8%;width:116%;top:35%;height:16%}.orbit-system{width:80vw;height:32vh;min-width:250px;min-height:220px}.brand-lockup{top:42%}.logo-stage{width:min(72vw,300px);height:min(25vh,160px)}.tagline{letter-spacing:.16em}.orbit b{width:4px;height:4px}}
      @media(prefers-reduced-motion:reduce){.atmosphere,.orbit,.quantum-core i{animation:none!important}.scene *{scroll-behavior:auto!important}}
      .scene.is-reduced .grid{opacity:.07}.scene.is-reduced .signal{transition:none}
    `;
  }

  bindEvents() {
    this.scene = this.shadowRoot.querySelector(".scene");
    this.signal = this.shadowRoot.querySelector(".signal");
    this.orbits = this.shadowRoot.querySelector(".orbit-system");
    this.core = this.shadowRoot.querySelector(".quantum-core");
    this.logoStage = this.shadowRoot.querySelector(".logo-stage");
    this.referenceLogo = this.shadowRoot.querySelector(".reference-logo");
    this.brandName = this.shadowRoot.querySelector(".brand-name");
    this.tagline = this.shadowRoot.querySelector(".tagline");
    this.ring = this.shadowRoot.querySelector(".pulse-ring");
    this.progress = this.shadowRoot.querySelector(".timeline-fill");
    this.phaseLabel = this.shadowRoot.querySelector(".phase-label");
    this.runtimeStatus = document.getElementById("runtime-status");
    this.fileStatus = document.getElementById("file-status");
    this.logoPreview = document.getElementById("uploaded-logo-preview");
    this.removeLogoButton = document.getElementById("remove-logo");
    this.comparison = document.getElementById("logo-comparison");
    this.playButton = document.getElementById("play-toggle");
    this.playButton?.addEventListener("click", () => this.togglePlay());
    document.getElementById("controls-toggle")?.addEventListener("click", (event) => {
      const button = event.currentTarget;
      const content = document.getElementById("control-content");
      const expanded = button.getAttribute("aria-expanded") === "true";
      button.setAttribute("aria-expanded", String(!expanded));
      button.textContent = expanded ? "Controls" : "Close";
      content.hidden = expanded;
      button.closest(".preview-controls").classList.toggle("is-collapsed", expanded);
    });
    document.getElementById("replay")?.addEventListener("click", () => this.replay());
    document.getElementById("performance")?.addEventListener("change", (event) => {
      this.particleField.setMode(event.target.value);
      this.setRuntimeStatus(`Animation status: playing · ${event.target.value} particle mode`);
    });
    document.getElementById("reduced-motion")?.addEventListener("change", (event) => {
      this.manualReduced = event.target.checked;
      this.syncMotionPreference();
      this.replay();
    });
    document.getElementById("logo-file")?.addEventListener("change", (event) => {
      void this.loadLogo(event.target.files?.[0]);
      event.target.value = "";
    });
    this.removeLogoButton?.addEventListener("click", () => this.removeLogo());
    document.getElementById("reset-logo")?.addEventListener("click", () => this.resetLogo());
    document.getElementById("compare-toggle")?.addEventListener("click", (event) => this.toggleComparison(event.currentTarget));
    this.bindDropZone();
    this.onPreferenceChange = () => this.syncMotionPreference();
    reducedPreference.addEventListener("change", this.onPreferenceChange);
  }

  get reducedMotion() {
    return this.manualReduced || reducedPreference.matches;
  }

  syncMotionPreference() {
    this.particleField?.setReducedMotion(this.reducedMotion);
    this.scene?.classList.toggle("is-reduced", this.reducedMotion);
    const status = document.getElementById("motion-status");
    if (status) status.textContent = `Reduced motion: ${this.reducedMotion ? "on" : "off"}`;
  }

  bindDropZone() {
    const dropZone = document.getElementById("logo-drop-zone");
    if (!dropZone) return;
    for (const eventName of ["dragenter", "dragover"]) {
      dropZone.addEventListener(eventName, (event) => {
        event.preventDefault();
        dropZone.classList.add("is-dragging");
      });
    }
    for (const eventName of ["dragleave", "drop"]) {
      dropZone.addEventListener(eventName, (event) => {
        event.preventDefault();
        if (eventName === "drop" || !dropZone.contains(event.relatedTarget)) {
          dropZone.classList.remove("is-dragging");
        }
      });
    }
    dropZone.addEventListener("drop", (event) => {
      void this.loadLogo(event.dataTransfer?.files?.[0]);
    });
  }

  async loadLogo(file) {
    if (!file) return;
    if (file.size > MAX_LOGO_BYTES) {
      this.setLogoStatus("Logo exceeds the 5 MB limit. Choose a smaller file.");
      return;
    }
    const extension = file.name.split(".").pop()?.toLowerCase() ?? "";
    const allowedMimeTypes = ACCEPTED_FORMATS.get(extension);
    if (!allowedMimeTypes || (file.type && !allowedMimeTypes.includes(file.type))) {
      this.setLogoStatus("Unsupported image. Use PNG, JPG, JPEG, WEBP, or a safe SVG.");
      return;
    }

    let sourceFile = file;
    if (extension === "svg") {
      try {
        const sanitized = this.sanitizeSvg(await file.text());
        sourceFile = new Blob([sanitized], { type: "image/svg+xml" });
      } catch (error) {
        this.setLogoStatus(error.message);
        return;
      }
    }
    const nextObjectUrl = URL.createObjectURL(sourceFile);
    const loaded = await this.loadLogoSource(nextObjectUrl, file.name, { isObjectUrl: true });
    if (!loaded) URL.revokeObjectURL(nextObjectUrl);
  }

  sanitizeSvg(source) {
    const documentSvg = new DOMParser().parseFromString(source, "image/svg+xml");
    const root = documentSvg.documentElement;
    if (root.localName !== "svg" || documentSvg.querySelector("parsererror")) {
      throw new Error("SVG is malformed and could not be loaded.");
    }
    documentSvg.querySelectorAll("script,foreignObject,iframe,object,embed,style,audio,video").forEach((node) => node.remove());
    for (const element of [root, ...documentSvg.querySelectorAll("*")]) {
      for (const attribute of [...element.attributes]) {
        const name = attribute.name.toLowerCase();
        const value = attribute.value.trim().toLowerCase();
        if (name.startsWith("on") || name === "src" || name === "srcdoc") {
          element.removeAttribute(attribute.name);
        } else if ((name === "href" || name.endsWith(":href")) && !value.startsWith("#")) {
          element.removeAttribute(attribute.name);
        } else if (name === "style" && (value.includes("url(") || value.includes("@import") || value.includes("expression("))) {
          element.removeAttribute(attribute.name);
        }
      }
    }
    return new XMLSerializer().serializeToString(root);
  }

  async loadBundledLogo() {
    if (config.officialLogoAsset) {
      const assetName = config.officialLogoAsset;
      const source = new URL(`../assets/${assetName}`, import.meta.url).href;
      if (await this.loadLogoSource(source, assetName, { isDefault: true })) return;
    }
    this.setLogoStatus(MISSING_LOGO_MESSAGE);
    this.logoStage.classList.add("missing");
    if (this.removeLogoButton) this.removeLogoButton.disabled = true;
  }

  loadLogoSource(source, label, options = {}) {
    const request = ++this.logoRequest;
    return new Promise((resolve) => {
      const onLoad = () => {
        if (request !== this.logoRequest) {
          resolve(false);
          return;
        }
        if (this.referenceLogo.naturalWidth * this.referenceLogo.naturalHeight > MAX_LOGO_PIXELS) {
          this.referenceLogo.removeAttribute("src");
          if (options.isObjectUrl) URL.revokeObjectURL(source);
          this.setLogoStatus("Image dimensions exceed the 40 megapixel preview limit.");
          resolve(false);
          return;
        }
        if (this.logoObjectUrl && this.logoObjectUrl !== source) URL.revokeObjectURL(this.logoObjectUrl);
        this.logoObjectUrl = options.isObjectUrl ? source : null;
        this.logoSelection = { source, label, isDefault: Boolean(options.isDefault) };
        this.referenceLogo.classList.add("loaded");
        this.logoStage.classList.remove("missing");
        if (this.logoPreview) {
          this.logoPreview.src = source;
          this.logoPreview.hidden = false;
        }
        if (this.removeLogoButton) this.removeLogoButton.disabled = false;
        const comparisonReference = document.getElementById("comparison-reference");
        const comparisonFinalImage = document.getElementById("comparison-final-image");
        const comparisonWordmark = document.getElementById("comparison-wordmark");
        const comparisonEmpty = document.getElementById("comparison-empty");
        if (comparisonReference) {
          comparisonReference.src = source;
          comparisonReference.hidden = false;
        }
        if (comparisonFinalImage) {
          comparisonFinalImage.src = source;
          comparisonFinalImage.hidden = false;
        }
        if (comparisonWordmark) comparisonWordmark.hidden = true;
        if (comparisonEmpty) comparisonEmpty.hidden = true;
        this.setLogoStatus(`Loaded: ${label} · ${this.referenceLogo.naturalWidth} × ${this.referenceLogo.naturalHeight}`);
        this.replay();
        resolve(true);
      };
      this.referenceLogo.onload = onLoad;
      this.referenceLogo.onerror = () => {
        if (request !== this.logoRequest) {
          resolve(false);
          return;
        }
        if (options.isObjectUrl) URL.revokeObjectURL(source);
        resolve(false);
      };
      this.referenceLogo.src = source;
    });
  }

  removeLogo() {
    this.logoRequest += 1;
    if (this.logoObjectUrl) URL.revokeObjectURL(this.logoObjectUrl);
    this.logoObjectUrl = null;
    this.logoSelection = null;
    this.referenceLogo.onload = null;
    this.referenceLogo.onerror = null;
    this.referenceLogo.removeAttribute("src");
    this.referenceLogo.classList.remove("loaded");
    if (this.logoPreview) {
      this.logoPreview.removeAttribute("src");
      this.logoPreview.hidden = true;
    }
    const comparisonReference = document.getElementById("comparison-reference");
    const comparisonFinalImage = document.getElementById("comparison-final-image");
    const comparisonWordmark = document.getElementById("comparison-wordmark");
    const comparisonEmpty = document.getElementById("comparison-empty");
    if (comparisonReference) {
      comparisonReference.removeAttribute("src");
      comparisonReference.hidden = true;
    }
    if (comparisonFinalImage) {
      comparisonFinalImage.removeAttribute("src");
      comparisonFinalImage.hidden = true;
    }
    if (comparisonWordmark) comparisonWordmark.hidden = false;
    if (comparisonEmpty) comparisonEmpty.hidden = false;
    this.logoStage.classList.add("missing");
    if (this.removeLogoButton) this.removeLogoButton.disabled = true;
    this.setLogoStatus(MISSING_LOGO_MESSAGE);
    this.replay();
  }

  async resetLogo() {
    this.removeLogo();
    await this.loadBundledLogo();
  }

  setLogoStatus(message) {
    if (this.fileStatus) this.fileStatus.textContent = message;
  }

  setRuntimeStatus(message) {
    if (this.runtimeStatus && this.runtimeStatus.textContent !== message) {
      this.runtimeStatus.textContent = message;
    }
  }

  toggleComparison(button) {
    const isExpanded = button.getAttribute("aria-expanded") === "true";
    button.setAttribute("aria-expanded", String(!isExpanded));
    button.textContent = isExpanded ? "Show logo comparison" : "Hide logo comparison";
    this.comparison.hidden = isExpanded;
  }

  togglePlay() {
    const now = performance.now();
    this.playing = !this.playing;
    if (this.playing) {
      const pausedFor = this.pausedAt ? now - this.pausedAt : 0;
      this.startTime += pausedFor;
      this.particleField.startedAt += pausedFor;
      this.particleField.lastFrameAt = 0;
      this.particleField.sampleStartedAt = 0;
      this.particleField.sampleFrames = 0;
      this.frameId = requestAnimationFrame(this.tick);
    } else {
      this.pausedAt = now;
      cancelAnimationFrame(this.frameId);
      this.frameId = 0;
    }
    if (this.playButton) {
      this.playButton.textContent = this.playing ? "Pause" : "Play";
      this.playButton.setAttribute("aria-label", this.playing ? "Pause animation" : "Resume animation");
      this.setRuntimeStatus(`Animation status: ${this.playing ? "playing" : "paused"}`);
    }
  }

  replay() {
    this.elapsed = 0;
    this.startTime = performance.now();
    this.pausedAt = 0;
    this.playing = true;
    this.signal.classList.remove("is-visible");
    this.orbits.classList.remove("is-visible");
    this.core.classList.remove("is-visible");
    this.ring.classList.remove("fire");
    this.logoStage.classList.remove("revealed");
    this.logoStage.classList.toggle("missing", !this.referenceLogo.classList.contains("loaded"));
    this.brandName.classList.remove("revealed");
    this.tagline.classList.remove("revealed");
    this.progress.style.width = "0%";
    this.phaseLabel.style.opacity = "1";
    this.particleField.startedAt = this.startTime;
    this.particleField.resetParticles();
    if (!this.frameId) this.frameId = requestAnimationFrame(this.tick);
    if (this.playButton) {
      this.playButton.textContent = "Pause";
      this.playButton.setAttribute("aria-label", "Pause animation");
    }
    this.setRuntimeStatus("Animation status: playing · replaying");
  }

  tick(timestamp) {
    if (!this.playing) {
      this.frameId = 0;
      return;
    }
    this.frameId = requestAnimationFrame(this.tick);
    const totalDuration = this.reducedMotion ? 950 : config.durationMs + config.holdMs;
    if (this.playing) this.elapsed = Math.min(timestamp - this.startTime, totalDuration);
    this.particleField.update(timestamp);
    const t = this.elapsed;
    const timing = config.timings;
    this.progress.style.width = `${Math.min(100, (t / (this.reducedMotion ? totalDuration : config.durationMs)) * 100)}%`;
    this.reveal(!this.reducedMotion && t >= timing.signal, this.signal, "is-visible");
    this.reveal(!this.reducedMotion && t >= timing.orbit, this.orbits, "is-visible");
    this.reveal(t >= (this.reducedMotion ? 70 : timing.orbit), this.core, "is-visible");
    this.reveal(t >= (this.reducedMotion ? 120 : timing.logo), this.logoStage, "revealed");
    this.reveal(t >= (this.reducedMotion ? 120 : timing.logo) && !this.referenceLogo.classList.contains("loaded"), this.logoStage, "missing");
    this.reveal(t >= (this.reducedMotion ? 270 : timing.brand), this.brandName, "revealed");
    this.reveal(t >= (this.reducedMotion ? 390 : timing.tagline), this.tagline, "revealed");
    if (!this.reducedMotion && t >= timing.pulseRing && !this.ringFired) {
      this.ring.classList.remove("fire");
      void this.ring.offsetWidth;
      this.ring.classList.add("fire");
      this.ringFired = true;
    }
    if (this.reducedMotion || t < timing.pulseRing) this.ringFired = false;
    const phase = this.reducedMotion && t >= 390 ? "PERSONAL HEALTHCARE INTELLIGENCE" : this.phaseFor(t);
    if (this.phaseLabel.textContent !== phase) this.phaseLabel.textContent = phase;
    this.phaseLabel.style.opacity = (this.reducedMotion && t >= 390) || (!this.reducedMotion && t >= timing.tagline) ? "0" : "1";
    this.setRuntimeStatus(`Animation status: ${this.playing ? "playing" : "complete"} · ${phase}`);
    if (this.particleField.metricsUpdatedAt !== this.lastDisplayedMetricAt) {
      this.lastDisplayedMetricAt = this.particleField.metricsUpdatedAt;
      const mode = this.particleField.lowPowerFallback ? " · low-power fallback" : "";
      const fpsStatus = document.getElementById("fps-status");
      if (fpsStatus && this.particleField.metricsUpdatedAt) {
        fpsStatus.textContent = `Measured preview rate: ${this.particleField.measuredFps} FPS · ${this.particleField.frameDrops} slow frames${mode}`;
      }
    }
    if (t >= totalDuration && this.playing) {
      this.playing = false;
      if (this.playButton) {
        this.playButton.textContent = "Play";
        this.playButton.setAttribute("aria-label", "Play animation");
      }
      this.setRuntimeStatus("Animation status: complete · final frame");
    }
  }

  reveal(active, element, className) {
    if (active) element.classList.add(className);
    else element.classList.remove(className);
  }

  phaseFor(t) {
    const timing = config.timings;
    if (t < timing.signal) return "DATA CONVERGENCE";
    if (t < timing.orbit) return "SIGNAL EMERGENCE";
    if (t < timing.pulseRing) return "QUANTUM STATE";
    if (t < timing.converge) return "QUANTUM PULSE";
    if (t < timing.logo) return "INTELLIGENCE FORMED";
    if (t < timing.tagline) return "MEDIQUANTUM AI";
    return "PERSONAL HEALTHCARE INTELLIGENCE";
  }
}

if (typeof customElements !== "undefined" && !customElements.get("quantum-logo-intro")) {
  customElements.define("quantum-logo-intro", QuantumLogoIntro);
}