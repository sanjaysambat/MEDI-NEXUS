import { animationConfig as config } from "./animation-config.js";

const clamp = (value, min, max) => Math.min(max, Math.max(min, value));
const smooth = (value) => {
  const t = clamp(value, 0, 1);
  return t * t * (3 - 2 * t);
};

function signalY(progress) {
  const x = progress;
  const peaks = [
    [0.31, -0.15, 0.014],
    [0.345, 0.38, 0.009],
    [0.38, -0.22, 0.014],
    [0.68, -0.11, 0.02],
    [0.705, 0.23, 0.013],
    [0.735, -0.12, 0.02],
  ];
  return peaks.reduce((sum, [center, height, width]) => {
    const distance = (x - center) / width;
    return sum + height * Math.exp(-(distance * distance));
  }, 0);
}

export class ParticleField {
  constructor(canvas, mode = "auto", reducedMotion = false) {
    this.canvas = canvas;
    this.context = canvas.getContext("2d", { alpha: true, desynchronized: true });
    this.mode = mode;
    this.reducedMotion = reducedMotion;
    this.particles = [];
    this.startedAt = performance.now();
    this.frame = 0;
    this.lastFrameAt = 0;
    this.sampleStartedAt = 0;
    this.sampleFrames = 0;
    this.slowWindows = 0;
    this.lowPowerFallback = false;
    this.frameDrops = 0;
    this.metricsUpdatedAt = 0;
    this.measuredFps = 0;
    this.resizeObserver = new ResizeObserver(() => this.resize());
    this.resizeObserver.observe(canvas);
    this.resize();
  }

  setMode(mode) {
    this.mode = mode;
    this.lowPowerFallback = mode === "low";
    this.slowWindows = 0;
    this.resetParticles();
  }

  setReducedMotion(enabled) {
    this.reducedMotion = enabled;
    this.resetParticles();
  }

  resize() {
    const rect = this.canvas.getBoundingClientRect();
    this.width = Math.max(1, rect.width);
    this.height = Math.max(1, rect.height);
    this.dpr = Math.min(window.devicePixelRatio || 1, 1.5);
    this.canvas.width = Math.round(this.width * this.dpr);
    this.canvas.height = Math.round(this.height * this.dpr);
    this.context.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);
    this.resetParticles();
  }

  resetParticles() {
    const compact = this.width < 640;
    const count = this.reducedMotion
      ? config.reducedParticleCount
      : this.mode === "low" || this.lowPowerFallback
        ? config.lowPowerParticleCount
        : compact
          ? config.mobileParticleCount
          : config.particleCount;
    this.particles = Array.from({ length: count }, (_, index) => {
      const seed = index + 1;
      const x = ((seed * 0.61803398875) % 1) * this.width;
      const y = ((seed * 0.75487766625) % 1) * this.height;
      return {
        x,
        y,
        originX: x,
        originY: y,
        phase: (seed * 2.39996322973) % (Math.PI * 2),
        size: 0.65 + (seed % 4) * 0.26,
        hue: seed % 5,
      };
    });
  }

  update(time) {
    this.measureFrame(time);
    const { context: ctx, width, height } = this;
    const centerX = width * 0.5;
    const centerY = height * 0.42;
    const elapsed = this.reducedMotion ? 0 : Math.max(0, time - this.startedAt);
    const phaseData = smooth((elapsed - 180) / 1150);
    const phaseSignal = smooth((elapsed - config.timings.signal) / 1200);
    const phaseOrbit = smooth((elapsed - config.timings.orbit) / 1250);
    const phaseConverge = smooth((elapsed - config.timings.converge) / 1000);
    const logoFade = smooth((elapsed - config.timings.logo) / 950);
    const orbitStrength = phaseOrbit * (1 - phaseConverge * 0.84);
    const signalStrength = (1 - phaseOrbit * 0.92) * phaseSignal;
    const pixelScale = width < 640 ? 0.76 : 1;

    ctx.clearRect(0, 0, width, height);
    this.drawConnections(ctx, centerX, centerY, signalStrength, orbitStrength);

    this.particles.forEach((particle, index) => {
      const orbitT = particle.phase + elapsed * 0.00035 * config.orbitSpeed * (index % 2 ? -1 : 1);
      const orbitX = centerX + Math.cos(orbitT) * width * (0.13 + (index % 4) * 0.018);
      const orbitY = centerY + Math.sin(orbitT) * height * (0.105 + (index % 3) * 0.018);
      const signalX = width * (0.12 + ((index * 0.61803398875) % 0.76));
      const signalProgress = signalX / width;
      const signalTargetY = centerY + signalY(signalProgress) * height * 0.52;
      const convergeX = centerX + Math.cos(particle.phase) * width * 0.035;
      const convergeY = centerY + Math.sin(particle.phase) * height * 0.035;

      let targetX = particle.originX + (centerX - particle.originX) * phaseData;
      let targetY = particle.originY + (centerY - particle.originY) * phaseData;
      targetX += (signalX - targetX) * signalStrength;
      targetY += (signalTargetY - targetY) * signalStrength;
      targetX += (orbitX - targetX) * orbitStrength;
      targetY += (orbitY - targetY) * orbitStrength;
      targetX += (convergeX - targetX) * phaseConverge;
      targetY += (convergeY - targetY) * phaseConverge;

      const drift = this.reducedMotion ? 0 : Math.sin(elapsed * 0.00055 + particle.phase) * 1.8 * pixelScale;
      const tracking = this.reducedMotion ? 1 : config.particleSpeed;
      particle.x += (targetX + drift - particle.x) * (0.018 * tracking);
      particle.y += (targetY - particle.y) * (0.018 * tracking);

      const opacity = (0.16 + 0.5 * phaseData + 0.28 * signalStrength + 0.26 * orbitStrength) * (1 - logoFade * 0.7);
      const color = [config.colors.cyan, config.colors.blue, config.colors.teal, config.colors.violet, "#c4e9ff"][particle.hue];
      ctx.beginPath();
      ctx.fillStyle = color;
      ctx.globalAlpha = clamp(opacity, 0.04, 0.9);
      ctx.shadowColor = color;
      ctx.shadowBlur = (4 + 5 * signalStrength + 7 * orbitStrength)
        * (this.mode === "low" || this.lowPowerFallback ? 0.45 : 1);
      ctx.arc(particle.x, particle.y, particle.size * pixelScale, 0, Math.PI * 2);
      ctx.fill();
    });
    ctx.globalAlpha = 1;
    ctx.shadowBlur = 0;

    if (!this.reducedMotion && this.mode !== "low" && !this.lowPowerFallback && this.frame % 2 === 0) {
      this.drawCore(ctx, centerX, centerY, elapsed, signalStrength, orbitStrength);
    }
    this.frame += 1;
  }

  measureFrame(time) {
    if (this.lastFrameAt) {
      const frameDuration = time - this.lastFrameAt;
      if (frameDuration > 22) this.frameDrops += 1;
    }
    this.lastFrameAt = time;
    this.sampleFrames += 1;
    if (!this.sampleStartedAt) this.sampleStartedAt = time;
    const elapsed = time - this.sampleStartedAt;
    if (elapsed < 1000) return;

    this.measuredFps = Math.round((this.sampleFrames * 1000) / elapsed);
    this.metricsUpdatedAt = time;
    this.sampleStartedAt = time;
    this.sampleFrames = 0;
    if (this.mode === "auto" && !this.reducedMotion) {
      this.slowWindows = this.measuredFps < 45 ? this.slowWindows + 1 : 0;
      if (this.slowWindows >= 2 && !this.lowPowerFallback) {
        this.lowPowerFallback = true;
        this.resetParticles();
      }
    }
  }

  drawConnections(ctx, centerX, centerY, signalStrength, orbitStrength) {
    if (signalStrength < 0.05 && orbitStrength < 0.05) return;
    const stride = this.mode === "low" ? 11 : 7;
    ctx.lineWidth = 0.55;
    for (let index = 0; index < this.particles.length; index += stride) {
      const particle = this.particles[index];
      const distance = Math.hypot(particle.x - centerX, particle.y - centerY);
      if (distance > Math.min(this.width, this.height) * 0.28) continue;
      ctx.beginPath();
      ctx.moveTo(particle.x, particle.y);
      const next = this.particles[(index + stride) % this.particles.length];
      ctx.lineTo(next.x, next.y);
      ctx.strokeStyle = config.colors.cyan;
      ctx.globalAlpha = 0.08 + Math.max(signalStrength, orbitStrength) * 0.12;
      ctx.stroke();
    }
    ctx.globalAlpha = 1;
  }

  drawCore(ctx, x, y, elapsed, signal, orbit) {
    const pulse = 1 + Math.sin(elapsed * 0.0038) * 0.12 * (signal + orbit);
    const radius = 2.2 * pulse;
    const glow = ctx.createRadialGradient(x, y, 0, x, y, 28 + 10 * orbit);
    glow.addColorStop(0, "rgba(142, 237, 255, 0.72)");
    glow.addColorStop(0.16, "rgba(95, 176, 255, 0.22)");
    glow.addColorStop(1, "rgba(95, 176, 255, 0)");
    ctx.beginPath();
    ctx.fillStyle = glow;
    ctx.arc(x, y, 28 + 10 * orbit, 0, Math.PI * 2);
    ctx.fill();
    ctx.beginPath();
    ctx.fillStyle = "#d8faff";
    ctx.globalAlpha = 0.5 + orbit * 0.45;
    ctx.arc(x, y, radius, 0, Math.PI * 2);
    ctx.fill();
    ctx.globalAlpha = 1;
  }

  destroy() {
    this.resizeObserver.disconnect();
    this.context.clearRect(0, 0, this.width, this.height);
  }
}