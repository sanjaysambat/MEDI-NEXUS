"use client";

import React, { useEffect, useRef, useState } from "react";
import * as THREE from "three";

export interface CosmosGalaxyCanvasProps {
  /** Current timeline elapsed milliseconds (0 to durationMs), updated via mutable ref for 0 React re-renders */
  elapsedRef: React.MutableRefObject<number>;
  durationMs: number;
  reducedMotion?: boolean;
}

/** Palette strictly aligned to MediNexus AI Reference Image */
const PALETTE = {
  cosmicBlack: 0x07000f,
  deepViolet: 0x16002e,
  darkPurple: 0x240044,
  primaryPurple: 0x7000ff,
  electricViolet: 0x9b35ff,
  neonMagenta: 0xe500ff,
  brightPink: 0xff35dc,
  holoBlueViolet: 0x8f9dff,
  neuralWhite: 0xf5efff,
};

function createStarGlowTexture(
  inner = "rgba(245,239,255,1)",
  mid = "rgba(229,0,255,0.72)",
  outer = "rgba(112,0,255,0.22)",
): THREE.CanvasTexture {
  const canvas = document.createElement("canvas");
  canvas.width = 64;
  canvas.height = 64;
  const ctx = canvas.getContext("2d");
  if (ctx) {
    const grad = ctx.createRadialGradient(32, 32, 0, 32, 32, 32);
    grad.addColorStop(0, inner);
    grad.addColorStop(0.22, mid);
    grad.addColorStop(0.56, outer);
    grad.addColorStop(1, "rgba(7,0,15,0)");
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, 64, 64);
  }
  const tex = new THREE.CanvasTexture(canvas);
  tex.needsUpdate = true;
  return tex;
}

function createNebulaCloudTexture(): THREE.CanvasTexture {
  const canvas = document.createElement("canvas");
  canvas.width = 128;
  canvas.height = 128;
  const ctx = canvas.getContext("2d");
  if (ctx) {
    const grad = ctx.createRadialGradient(64, 64, 2, 64, 64, 62);
    grad.addColorStop(0, "rgba(255,53,220,0.52)");
    grad.addColorStop(0.28, "rgba(229,0,255,0.34)");
    grad.addColorStop(0.58, "rgba(155,53,255,0.16)");
    grad.addColorStop(0.84, "rgba(36,0,68,0.05)");
    grad.addColorStop(1, "rgba(7,0,15,0)");
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, 128, 128);
  }
  const tex = new THREE.CanvasTexture(canvas);
  tex.needsUpdate = true;
  return tex;
}

/** Independently twinkling multi-depth starfield shader (zero flat uniform dots) */
function createTwinkleStarMaterial(glowTex: THREE.CanvasTexture, baseSize: number): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    uniforms: {
      uTex: { value: glowTex },
      uTime: { value: 0 },
      uBaseSize: { value: baseSize },
      uOpacity: { value: 0.92 },
    },
    vertexShader: `
      attribute float aScale;
      attribute float aPhase;
      attribute float aSpeed;
      varying vec3 vColor;
      varying float vTwinkle;
      uniform float uTime;
      uniform float uBaseSize;
      void main() {
        vColor = color;
        vTwinkle = 0.55 + 0.45 * sin(uTime * aSpeed + aPhase);
        vec4 mvPosition = modelViewMatrix * vec4(position, 1.0);
        gl_PointSize = uBaseSize * aScale * vTwinkle * (220.0 / max(1.0, -mvPosition.z));
        gl_Position = projectionMatrix * mvPosition;
      }
    `,
    fragmentShader: `
      uniform sampler2D uTex;
      uniform float uOpacity;
      varying vec3 vColor;
      varying float vTwinkle;
      void main() {
        vec4 tex = texture2D(uTex, gl_PointCoord);
        gl_FragColor = vec4(vColor, tex.a * vTwinkle * uOpacity);
      }
    `,
    vertexColors: true,
  });
}

/**
 * Custom GLSL Sculpted AI Human Hologram Shader:
 * - Organic 3D anatomical vertex relief, subtle head nod, respiratory chest expansion & arm/palm motion
 * - Strict reference color grading (#8F9DFF blue-violet skin/rim, #9B35FF/#E500FF edges, #FF35DC heart)
 * - Gradual particle-assembly emergence (Stage 02) & animated electrical neural waves
 */
function createAIHumanShaderMaterial(frontTex: THREE.Texture): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    side: THREE.DoubleSide,
    uniforms: {
      uFrontTex: { value: frontTex },
      uTime: { value: 0 },
      uAlpha: { value: 0 },
      uAssemble: { value: 0 },
      uNeuralBoost: { value: 0 },
      uHeartPulse: { value: 0.85 },
    },
    vertexShader: `
      varying vec2 vUv;
      varying float vRelDepth;
      uniform float uTime;
      void main() {
        vUv = uv;
        vec3 pos = position;

        // Distance ratios for localized subtle organic human movement
        float headMask = smoothstep(0.68, 0.90, uv.y) * (1.0 - smoothstep(0.12, 0.24, abs(uv.x - 0.5)));
        float chestMask = smoothstep(0.28, 0.55, uv.y) * (1.0 - smoothstep(0.55, 0.72, uv.y)) * (1.0 - smoothstep(0.12, 0.24, abs(uv.x - 0.5)));
        float armDist = smoothstep(0.14, 0.48, abs(uv.x - 0.5));
        float palmTipMask = smoothstep(0.32, 0.49, abs(uv.x - 0.5));

        // 1. Subtle breathing chest expansion + shoulder elevation
        float breath = sin(uTime * 1.85);
        pos.z += chestMask * (0.065 + 0.032 * breath);
        pos.y += chestMask * 0.014 * breath;

        // 2. Slight natural head movement
        pos.x += headMask * sin(uTime * 0.72) * 0.018;
        pos.y += headMask * cos(uTime * 0.95) * 0.015;
        pos.z += headMask * 0.08;

        // 3. Subtle shoulder, arm & open palm/finger motion
        float armWave = sin(uTime * 1.85 - armDist * 2.4);
        pos.y += armDist * armWave * 0.036;
        pos.z += armDist * cos(uTime * 1.1 + uv.x * 4.0) * 0.025 + palmTipMask * 0.04;

        // Spherical 3D bust curvature so +/- perspective sway shows genuine 3D relief
        float radial = length((uv - vec2(0.5, 0.48)) * vec2(1.4, 1.0));
        pos.z += max(0.0, 1.0 - radial * radial) * 0.34;
        vRelDepth = pos.z;

        gl_Position = projectionMatrix * modelViewMatrix * vec4(pos, 1.0);
      }
    `,
    fragmentShader: `
      uniform sampler2D uFrontTex;
      uniform float uTime;
      uniform float uAlpha;
      uniform float uAssemble;
      uniform float uNeuralBoost;
      uniform float uHeartPulse;
      varying vec2 vUv;
      varying float vRelDepth;

      void main() {
        vec3 rawTex = texture2D(uFrontTex, vUv).rgb;
        float lum = max(rawTex.r, max(rawTex.g, rawTex.b));
        // Broad clean anatomical silhouette mask so shoulders, chest, arms & hands stay solid, thick & 3D
        float bodyMask = smoothstep(0.014, 0.09, lum);
        float innerVolume = smoothstep(0.04, 0.28, lum);

        // Gradual Stage 02 particle/body assembly emerging outward from chest heart & center core
        vec2 heartUv = vec2(0.5, 0.52);
        float distHeart = length(vUv - heartUv);
        float assembleField = distHeart * 0.78 + abs(vUv.y - 0.5) * 0.32;
        float assembleMask = smoothstep(uAssemble * 1.15 + 0.1, uAssemble * 1.15 - 0.16, assembleField);
        float assembleRim = smoothstep(0.0, 0.24, assembleMask) * (1.0 - smoothstep(0.24, 0.78, assembleMask)) * (1.0 - smoothstep(0.86, 1.0, uAssemble));

        // Grade strictly into reference palette: strong #8F9DFF blue-violet anatomy + #9B35FF/#E500FF edges + #FF35DC heart
        vec3 deepBody = vec3(0.22, 0.08, 0.58);     // thick translucent indigo-violet core
        vec3 blueViolet = vec3(0.561, 0.616, 1.0);   // #8F9DFF
        vec3 elecViolet = vec3(0.608, 0.208, 1.0);   // #9B35FF
        vec3 neonMagenta = vec3(0.898, 0.0, 1.0);    // #E500FF
        vec3 brightPink = vec3(1.0, 0.208, 0.863);   // #FF35DC
        vec3 neuralWhite = vec3(0.961, 0.937, 1.0);  // #F5EFFF

        float midTone = smoothstep(0.05, 0.42, lum);
        float brightFilament = smoothstep(0.38, 0.88, lum);
        vec3 gradedBody = mix(deepBody, mix(elecViolet, blueViolet, 0.74), innerVolume);
        gradedBody = mix(gradedBody, blueViolet * 1.14, midTone * 0.75);
        gradedBody = mix(gradedBody, mix(neonMagenta, neuralWhite, 0.62), brightFilament * 0.92);

        // Animated flowing neural electricity waves traveling along chest, shoulders & arms
        float pulseWaveA = pow(0.5 + 0.5 * sin(distHeart * 26.0 - uTime * 4.4), 3.0);
        float pulseWaveB = pow(0.5 + 0.5 * sin(abs(vUv.x - 0.5) * 28.0 - uTime * 3.2), 3.0);
        float neuralCurrent = brightFilament * (0.28 * pulseWaveA + 0.22 * pulseWaveB) * uNeuralBoost;

        // Luminous #FF35DC chest heart glow pulsing cleanly without washing out chest musculature
        float heartCore = exp(-distHeart * 10.5) * 0.54 * uHeartPulse;
        float heartHalo = exp(-distHeart * 4.8) * 0.2 * uHeartPulse;

        vec3 finalCol = gradedBody
          + mix(elecViolet, brightPink, 0.65) * neuralCurrent
          + brightPink * (heartCore + heartHalo)
          + neonMagenta * assembleRim * 1.1;

        float edgeX = smoothstep(0.015, 0.12, vUv.x) * (1.0 - smoothstep(0.88, 0.985, vUv.x));
        float edgeY = smoothstep(0.08, 0.28, vUv.y) * (1.0 - smoothstep(0.92, 0.99, vUv.y));

        // Maintain strong recognizable body opacity (~0.84+) so human never looks faint or skeletal
        float solidOpacity = mix(0.74, 0.98, innerVolume);
        float outAlpha = bodyMask * solidOpacity * assembleMask * edgeX * edgeY * uAlpha;
        if (outAlpha < 0.01) discard;
        gl_FragColor = vec4(finalCol, clamp(outAlpha, 0.0, 1.0));
      }
    `,
  });
}

/** Flowing purple-magenta cosmic aurora ribbon shader along bottom horizon */
function createAuroraWaveMaterial(colorA: number, colorB: number): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    side: THREE.DoubleSide,
    blending: THREE.AdditiveBlending,
    uniforms: {
      uTime: { value: 0 },
      uColorA: { value: new THREE.Color(colorA) },
      uColorB: { value: new THREE.Color(colorB) },
      uOpacity: { value: 0.44 },
    },
    vertexShader: `
      uniform float uTime;
      varying vec2 vUv;
      varying float vCrest;
      void main() {
        vUv = uv;
        vec3 pos = position;
        float w1 = sin(pos.x * 0.44 + uTime * 1.15) * 0.44;
        float w2 = cos(pos.x * 0.78 - uTime * 0.88 + pos.y * 1.25) * 0.18;
        pos.z += w1 + w2;
        vCrest = (w1 + w2) * 0.5 + 0.5;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(pos, 1.0);
      }
    `,
    fragmentShader: `
      uniform vec3 uColorA;
      uniform vec3 uColorB;
      uniform float uOpacity;
      varying vec2 vUv;
      varying float vCrest;
      void main() {
        float fadeX = smoothstep(0.0, 0.18, vUv.x) * (1.0 - smoothstep(0.82, 1.0, vUv.x));
        float fadeY = smoothstep(0.0, 0.45, vUv.y) * (1.0 - smoothstep(0.55, 1.0, vUv.y));
        float silk = pow(sin(vUv.y * 3.14159), 1.4);
        vec3 col = mix(uColorA, uColorB, vCrest * 0.78 + vUv.y * 0.24);
        float alpha = fadeX * fadeY * silk * uOpacity;
        gl_FragColor = vec4(col, alpha);
      }
    `,
  });
}

/**
 * Builds the Heroic Sculpted AI Human Hologram + Luminous Heart + Animated Neural Sparks + Base Elliptical Ring.
 */
function buildAIHumanHologram(frontTex: THREE.Texture, glowTex: THREE.CanvasTexture) {
  const root = new THREE.Group();
  const humanMat = createAIHumanShaderMaterial(frontTex);

  // Soft dark-violet backdrop halo behind torso so background spiral glow never erodes human thickness
  const bodyContrastMat = new THREE.SpriteMaterial({
    map: glowTex,
    color: new THREE.Color(PALETTE.cosmicBlack),
    transparent: true,
    opacity: 0.0,
    depthWrite: false,
  });
  const bodyContrast = new THREE.Sprite(bodyContrastMat);
  bodyContrast.position.set(0, 0.22, -0.18);
  bodyContrast.scale.set(4.1, 3.3, 1);
  root.add(bodyContrast);

  // Heroic large half-body carrier matching Frame 02 & Frame 03 human prominence
  const bustGeom = new THREE.PlaneGeometry(4.95, 4.95, 48, 24);
  const bustMesh = new THREE.Mesh(bustGeom, humanMat);
  bustMesh.position.set(0, 0.12, 0.0);
  root.add(bustMesh);

  // Radiant #FF35DC Heartbeat Core Sprite centered over anatomical heart
  const heartGlowMat = new THREE.SpriteMaterial({
    map: glowTex,
    color: new THREE.Color(PALETTE.brightPink),
    transparent: true,
    opacity: 0.0,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
  });
  const heartGlow = new THREE.Sprite(heartGlowMat);
  heartGlow.position.set(0, 0.2, 0.36);
  heartGlow.scale.set(0.7, 0.7, 1);
  root.add(heartGlow);

  // Inner sharp #F5EFFF neural star flash at chest core
  const heartStarMat = new THREE.SpriteMaterial({
    map: glowTex,
    color: new THREE.Color(PALETTE.neuralWhite),
    transparent: true,
    opacity: 0.0,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
  });
  const heartStar = new THREE.Sprite(heartStarMat);
  heartStar.position.set(0, 0.2, 0.38);
  heartStar.scale.set(0.26, 0.26, 1);
  root.add(heartStar);

  // Subtle holographic emergence sparks orbiting torso & outstretched arms
  const sparkCount = 96;
  const sparkPos = new Float32Array(sparkCount * 3);
  for (let i = 0; i < sparkCount; i++) {
    const a = (i / sparkCount) * Math.PI * 2;
    const rad = 0.45 + Math.random() * 1.65;
    sparkPos[i * 3] = Math.cos(a) * rad * (Math.random() > 0.35 ? 1.2 : 0.42);
    sparkPos[i * 3 + 1] = -0.65 + Math.random() * 1.8;
    sparkPos[i * 3 + 2] = (Math.random() - 0.5) * 0.55;
  }
  const sparkGeom = new THREE.BufferGeometry();
  sparkGeom.setAttribute("position", new THREE.BufferAttribute(sparkPos, 3));
  const sparkMat = new THREE.PointsMaterial({
    size: 0.08,
    map: glowTex,
    color: new THREE.Color(PALETTE.neonMagenta),
    transparent: true,
    opacity: 0,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
  });
  const sparks = new THREE.Points(sparkGeom, sparkMat);
  root.add(sparks);

  // Multi-Layer Elliptical Waist Energy Rings beneath lower torso (Stage 02 -> 04)
  const baseRings = new THREE.Group();
  baseRings.position.set(0, -1.04, 0.05);
  const ringMatA = new THREE.MeshBasicMaterial({
    color: new THREE.Color(PALETTE.neonMagenta),
    transparent: true,
    opacity: 0.0,
    side: THREE.DoubleSide,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
  });
  const ringMatB = new THREE.MeshBasicMaterial({
    color: new THREE.Color(PALETTE.electricViolet),
    transparent: true,
    opacity: 0.0,
    side: THREE.DoubleSide,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
  });
  const ringMatC = new THREE.MeshBasicMaterial({
    color: new THREE.Color(PALETTE.holoBlueViolet),
    transparent: true,
    opacity: 0.0,
    side: THREE.DoubleSide,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
  });
  const ringA = new THREE.Mesh(new THREE.RingGeometry(1.18, 1.24, 96), ringMatA);
  ringA.rotation.x = Math.PI * 0.5;
  const ringB = new THREE.Mesh(new THREE.RingGeometry(0.8, 0.84, 80), ringMatB);
  ringB.rotation.x = Math.PI * 0.5;
  const ringC = new THREE.Mesh(new THREE.RingGeometry(1.52, 1.56, 96), ringMatC);
  ringC.rotation.x = Math.PI * 0.5;
  baseRings.add(ringA, ringB, ringC);
  root.add(baseRings);

  return {
    root,
    sparks,
    baseRings,
    setState: (
      timeSec: number,
      alpha: number,
      assemble: number,
      neuralBoost: number,
      ringScale: number,
    ) => {
      // Natural double-beat cardiac pulse wave
      const beatCycle = (timeSec * 1.15) % 1;
      const lub = Math.exp(-Math.pow((beatCycle - 0.16) / 0.055, 2));
      const dub = 0.65 * Math.exp(-Math.pow((beatCycle - 0.34) / 0.07, 2));
      const pulse = 0.72 + 0.45 * (lub + dub);

      humanMat.uniforms.uTime.value = timeSec;
      humanMat.uniforms.uAlpha.value = alpha;
      humanMat.uniforms.uAssemble.value = assemble;
      humanMat.uniforms.uNeuralBoost.value = neuralBoost;
      humanMat.uniforms.uHeartPulse.value = pulse;

      bodyContrastMat.opacity = 0.62 * alpha;
      heartGlowMat.opacity = 0.56 * alpha * neuralBoost * pulse;
      heartGlow.scale.setScalar(0.58 + 0.16 * pulse);
      heartStarMat.opacity = 0.72 * alpha * neuralBoost * pulse;
      heartStar.scale.setScalar(0.2 + 0.08 * pulse);
      sparkMat.opacity = 0.62 * alpha * (0.35 + 0.65 * (1 - assemble * 0.35));

      baseRings.scale.setScalar(ringScale);
      ringMatA.opacity = 0.85 * alpha;
      ringMatB.opacity = 0.68 * alpha;
      ringMatC.opacity = 0.45 * alpha;
    },
  };
}

/**
 * 19-Second 5-Stage WebGL Engine Matching Reference Image & Strict Palette:
 *  - Stage 01 (0–2s):   Rotating multi-depth spiral galaxy + twinkling stars + multi-direction particles + aurora waves
 *  - Stage 02 (2–5s):   Heroic AI human emerges smoothly with breathing, chest heart pulse, neural energy & lower orbital ring
 *  - Stage 03 (5–10s):  Wide 3D orbital energy ring + traveling sparks active while 15 cards enter 1-by-1
 *  - Stage 04 (10–15s): Full 3D orbital showcase around living AI human
 *  - Stage 05 (15–19s): AI human dissolves smoothly for MediNexus AI climax over glowing spiral cosmos
 */
export function CosmosGalaxyCanvas({
  elapsedRef,
  durationMs,
  reducedMotion = false,
}: CosmosGalaxyCanvasProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const [webglFailed, setWebglFailed] = useState(false);

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;

    let renderer: THREE.WebGLRenderer;
    try {
      renderer = new THREE.WebGLRenderer({
        antialias: true,
        alpha: true,
        powerPreference: "high-performance",
      });
    } catch {
      setWebglFailed(true);
      return;
    }

    const domCanvas = renderer.domElement;
    const handleContextLost = (e: Event) => {
      e.preventDefault();
      setWebglFailed(true);
    };
    domCanvas.addEventListener("webglcontextlost", handleContextLost, false);

    const initW = container.clientWidth || window.innerWidth;
    const initH = container.clientHeight || window.innerHeight;
    const isMobileViewport = initW < 768;

    const dpr = Math.min(window.devicePixelRatio || 1, isMobileViewport ? 1.5 : 2);
    renderer.setPixelRatio(dpr);
    renderer.setSize(initW, initH);
    renderer.setClearColor(PALETTE.cosmicBlack, 0);
    container.appendChild(domCanvas);

    const scene = new THREE.Scene();
    scene.fog = new THREE.FogExp2(PALETTE.deepViolet, 0.024);

    const camera = new THREE.PerspectiveCamera(48, initW / initH, 0.1, 120);
    const getBaseCamZ = (aspect: number) => (aspect < 0.85 ? 8.3 : aspect < 1.35 ? 6.7 : 6.1);
    camera.position.set(0, 0.16, getBaseCamZ(initW / initH));

    const texLoader = new THREE.TextureLoader();
    const galaxyBackdropTex = texLoader.load("/images/loading-cosmos-galaxy.webp");
    galaxyBackdropTex.colorSpace = THREE.SRGBColorSpace;
    const humanFrontTex = texLoader.load("/images/loading-ai-human-front.webp");
    humanFrontTex.colorSpace = THREE.SRGBColorSpace;

    const glowTex = createStarGlowTexture();
    const nebulaTex = createNebulaCloudTexture();
    const orbTex = createStarGlowTexture("rgba(245,239,255,0.98)", "rgba(255,53,220,0.72)");

    // ── 1A. SPIRAL GALAXY BACKDROP WITH FLOWING NEBULA & ROTATION ────────────
    const skyMat = new THREE.ShaderMaterial({
      transparent: true,
      depthWrite: false,
      uniforms: {
        uTex: { value: galaxyBackdropTex },
        uTime: { value: 0 },
        uFadeIn: { value: 0.72 },
        uDimCenter: { value: 0 },
      },
      vertexShader: `
        varying vec2 vUv;
        void main() {
          vUv = uv;
          gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
        }
      `,
      fragmentShader: `
        uniform sampler2D uTex;
        uniform float uTime;
        uniform float uFadeIn;
        uniform float uDimCenter;
        varying vec2 vUv;
        void main() {
          vec2 center = vUv - vec2(0.5);
          float r = length(center);
          // Smooth continuous central-axis galaxy rotation + subtle organic nebula ripple
          float angle = uTime * 0.022 + sin(uTime * 0.25 - r * 3.0) * 0.035;
          float s = sin(angle);
          float c = cos(angle);
          vec2 rotUv = vec2(center.x * c - center.y * s, center.x * s + center.y * c) + vec2(0.5);
          vec3 col = texture2D(uTex, clamp(rotUv, 0.002, 0.998)).rgb;
          // Boost vivid purple & neon magenta richness while keeping dark contrast clean
          col = pow(col, vec3(0.92)) * vec3(1.16, 1.02, 1.2);
          float centerMask = 1.0 - uDimCenter * 0.62 * exp(-r * r * 8.5);
          gl_FragColor = vec4(clamp(col * centerMask * uFadeIn, 0.0, 1.0), 1.0);
        }
      `,
    });
    const skyPlane = new THREE.Mesh(new THREE.PlaneGeometry(32, 18), skyMat);
    skyPlane.position.set(0, 0.22, -8.5);
    scene.add(skyPlane);

    // ── 1B. VOLUMETRIC NEBULA CLOUDS + TWINKLING SPIRAL GALAXY ARMS ──────────
    const galaxyGroup = new THREE.Group();
    galaxyGroup.position.set(0, 0.45, -5.2);
    galaxyGroup.rotation.x = 0.62;
    scene.add(galaxyGroup);

    const branches = 4;
    const cCore = new THREE.Color(PALETTE.neuralWhite);
    const cPink = new THREE.Color(PALETTE.brightPink);
    const cMagenta = new THREE.Color(PALETTE.neonMagenta);
    const cViolet = new THREE.Color(PALETTE.electricViolet);
    const cDeep = new THREE.Color(PALETTE.primaryPurple);

    const cloudCount = isMobileViewport ? 240 : 480;
    const cloudPos = new Float32Array(cloudCount * 3);
    const cloudCol = new Float32Array(cloudCount * 3);
    for (let i = 0; i < cloudCount; i++) {
      const r = Math.pow(Math.random(), 1.15) * 13.5;
      const spin = r * 0.56;
      const branch = ((i % branches) / branches) * Math.PI * 2;
      const spread = (Math.random() - 0.5) * (0.75 + r * 0.16);
      cloudPos[i * 3] = Math.cos(branch + spin) * r + spread;
      cloudPos[i * 3 + 1] = (Math.random() - 0.5) * (0.35 + r * 0.04);
      cloudPos[i * 3 + 2] = Math.sin(branch + spin) * r + (Math.random() - 0.5) * (0.75 + r * 0.16);

      const c = new THREE.Color();
      if (r < 2.2) c.copy(cCore).lerp(cPink, r / 2.2);
      else if (r < 6.0) c.copy(cPink).lerp(cMagenta, (r - 2.2) / 3.8);
      else if (r < 10.0) c.copy(cMagenta).lerp(cViolet, (r - 6.0) / 4.0);
      else c.copy(cViolet).lerp(cDeep, (r - 10.0) / 3.5);
      cloudCol[i * 3] = c.r;
      cloudCol[i * 3 + 1] = c.g;
      cloudCol[i * 3 + 2] = c.b;
    }
    const cloudGeom = new THREE.BufferGeometry();
    cloudGeom.setAttribute("position", new THREE.BufferAttribute(cloudPos, 3));
    cloudGeom.setAttribute("color", new THREE.BufferAttribute(cloudCol, 3));
    const cloudMat = new THREE.PointsMaterial({
      size: 1.6,
      map: nebulaTex,
      vertexColors: true,
      transparent: true,
      opacity: 0.22,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    });
    const nebulaClouds = new THREE.Points(cloudGeom, cloudMat);
    galaxyGroup.add(nebulaClouds);

    const starArmCount = isMobileViewport ? 1800 : 4200;
    const starPos = new Float32Array(starArmCount * 3);
    const starCol = new Float32Array(starArmCount * 3);
    const starScale = new Float32Array(starArmCount);
    const starPhase = new Float32Array(starArmCount);
    const starSpeed = new Float32Array(starArmCount);

    for (let i = 0; i < starArmCount; i++) {
      const r = Math.pow(Math.random(), 1.35) * 14.5;
      const spin = r * 0.62;
      const branch = ((i % branches) / branches) * Math.PI * 2;
      const scatter = (Math.random() - 0.5) * (0.3 + r * 0.11);
      starPos[i * 3] = Math.cos(branch + spin) * r + scatter;
      starPos[i * 3 + 1] = (Math.random() - 0.5) * (0.45 + r * 0.05);
      starPos[i * 3 + 2] = Math.sin(branch + spin) * r + (Math.random() - 0.5) * (0.3 + r * 0.11);

      const c = new THREE.Color();
      if (r < 1.6) c.copy(cCore).lerp(cPink, r / 1.6);
      else if (r < 5.5) c.copy(cPink).lerp(cMagenta, (r - 1.6) / 3.9);
      else c.copy(cMagenta).lerp(cViolet, Math.min(1, (r - 5.5) / 8.5));
      starCol[i * 3] = c.r;
      starCol[i * 3 + 1] = c.g;
      starCol[i * 3 + 2] = c.b;

      starScale[i] = 0.65 + Math.random() * 1.45;
      starPhase[i] = Math.random() * Math.PI * 2;
      starSpeed[i] = 1.4 + Math.random() * 3.2;
    }
    const starGeom = new THREE.BufferGeometry();
    starGeom.setAttribute("position", new THREE.BufferAttribute(starPos, 3));
    starGeom.setAttribute("color", new THREE.BufferAttribute(starCol, 3));
    starGeom.setAttribute("aScale", new THREE.BufferAttribute(starScale, 1));
    starGeom.setAttribute("aPhase", new THREE.BufferAttribute(starPhase, 1));
    starGeom.setAttribute("aSpeed", new THREE.BufferAttribute(starSpeed, 1));
    const starMat = createTwinkleStarMaterial(glowTex, 0.24);
    const galaxyStars = new THREE.Points(starGeom, starMat);
    galaxyGroup.add(galaxyStars);

    // ── 2. FLOWING BOTTOM PURPLE-MAGENTA AURORA WAVES ────────────────────────
    const waveMatA = createAuroraWaveMaterial(PALETTE.primaryPurple, PALETTE.brightPink);
    waveMatA.uniforms.uOpacity.value = 0.58;
    const waveMatB = createAuroraWaveMaterial(PALETTE.electricViolet, PALETTE.neonMagenta);
    waveMatB.uniforms.uOpacity.value = 0.52;
    const waveA = new THREE.Mesh(new THREE.PlaneGeometry(26, 3.6, 56, 14), waveMatA);
    waveA.position.set(0, -1.95, -1.6);
    waveA.rotation.x = -1.18;
    scene.add(waveA);
    const waveB = new THREE.Mesh(new THREE.PlaneGeometry(26, 3.0, 48, 12), waveMatB);
    waveB.position.set(0, -1.78, -3.2);
    waveB.rotation.x = -1.25;
    waveB.rotation.z = 0.08;
    scene.add(waveB);

    // ── 3. MULTI-DIRECTIONAL DEPTH-PARALLAX PARTICLES (NO UNIFORM TRAVEL) ────
    const depthPalette = [
      new THREE.Color(PALETTE.brightPink),
      new THREE.Color(PALETTE.neonMagenta),
      new THREE.Color(PALETTE.electricViolet),
      new THREE.Color(PALETTE.holoBlueViolet),
      new THREE.Color(PALETTE.neuralWhite),
    ];

    const makeDepthStream = (
      count: number,
      vxRange: [number, number],
      vyRange: [number, number],
      vzRange: [number, number],
      zBounds: [number, number],
      size: number,
    ) => {
      const pos = new Float32Array(count * 3);
      const col = new Float32Array(count * 3);
      const scl = new Float32Array(count);
      const phs = new Float32Array(count);
      const spd = new Float32Array(count);
      const vel = new Float32Array(count * 3);

      for (let i = 0; i < count; i++) {
        pos[i * 3] = (Math.random() - 0.5) * 18;
        pos[i * 3 + 1] = (Math.random() - 0.5) * 11;
        pos[i * 3 + 2] = zBounds[0] + Math.random() * (zBounds[1] - zBounds[0]);

        vel[i * 3] = vxRange[0] + Math.random() * (vxRange[1] - vxRange[0]);
        vel[i * 3 + 1] = vyRange[0] + Math.random() * (vyRange[1] - vyRange[0]);
        vel[i * 3 + 2] = vzRange[0] + Math.random() * (vzRange[1] - vzRange[0]);

        const c = depthPalette[i % depthPalette.length];
        col[i * 3] = c.r;
        col[i * 3 + 1] = c.g;
        col[i * 3 + 2] = c.b;
        scl[i] = 0.65 + Math.random() * 1.4;
        phs[i] = Math.random() * Math.PI * 2;
        spd[i] = 1.6 + Math.random() * 2.8;
      }

      const geom = new THREE.BufferGeometry();
      geom.setAttribute("position", new THREE.BufferAttribute(pos, 3));
      geom.setAttribute("color", new THREE.BufferAttribute(col, 3));
      geom.setAttribute("aScale", new THREE.BufferAttribute(scl, 1));
      geom.setAttribute("aPhase", new THREE.BufferAttribute(phs, 1));
      geom.setAttribute("aSpeed", new THREE.BufferAttribute(spd, 1));
      const mat = createTwinkleStarMaterial(orbTex, size);
      const pts = new THREE.Points(geom, mat);
      scene.add(pts);
      return { pts, geom, mat, vel, count, zBounds };
    };

    // Stream A: Foreground rushing toward camera (+Z)
    const fgStream = makeDepthStream(isMobileViewport ? 140 : 300, [-0.15, 0.15], [-0.08, 0.08], [0.9, 2.2], [-10, 7.5], 0.28);
    // Stream B: Background receding deep into cosmos (-Z)
    const bgStream = makeDepthStream(isMobileViewport ? 140 : 280, [-0.1, 0.1], [-0.05, 0.05], [-1.4, -0.5], [-13, 3], 0.22);
    // Stream C: Lateral drifting cosmic stardust (±X curved paths)
    const latStream = makeDepthStream(isMobileViewport ? 120 : 240, [-0.85, 0.85], [-0.25, 0.25], [-0.2, 0.2], [-8, 5], 0.26);

    // Curved orbital energy ring particles encircling the outer human space (Stages 02–04)
    const ringParticleCount = isMobileViewport ? 56 : 110;
    const rpPos = new Float32Array(ringParticleCount * 3);
    const rpCol = new Float32Array(ringParticleCount * 3);
    const rpAngle = new Float32Array(ringParticleCount);
    const rpSpeed = new Float32Array(ringParticleCount);
    for (let i = 0; i < ringParticleCount; i++) {
      rpAngle[i] = (i / ringParticleCount) * Math.PI * 2;
      rpSpeed[i] = 0.28 + (i % 3) * 0.06;
      const c = i % 2 === 0 ? cPink : cViolet;
      rpCol[i * 3] = c.r;
      rpCol[i * 3 + 1] = c.g;
      rpCol[i * 3 + 2] = c.b;
    }
    const rpGeom = new THREE.BufferGeometry();
    rpGeom.setAttribute("position", new THREE.BufferAttribute(rpPos, 3));
    rpGeom.setAttribute("color", new THREE.BufferAttribute(rpCol, 3));
    const rpMat = new THREE.PointsMaterial({
      size: 0.15,
      map: orbTex,
      vertexColors: true,
      transparent: true,
      opacity: 0,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    });
    const ringParticles = new THREE.Points(rpGeom, rpMat);
    scene.add(ringParticles);

    // ── 4. HEROIC ANIMATED AI HUMAN HOLOGRAM ─────────────────────────────────
    const aiCharacter = buildAIHumanHologram(humanFrontTex, glowTex);
    aiCharacter.root.position.set(0, 0.18, 0.22);
    aiCharacter.setState(0, 0, 0, 0, 0.72);
    scene.add(aiCharacter.root);

    const onResize = () => {
      if (!container) return;
      const w = container.clientWidth || window.innerWidth;
      const h = container.clientHeight || window.innerHeight;
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      renderer.setSize(w, h);
    };
    window.addEventListener("resize", onResize);

    let frameId = 0;
    let lastPerf = typeof performance !== "undefined" ? performance.now() : Date.now();
    const durScale = durationMs / 19000;

    const renderLoop = () => {
      const nowPerf = typeof performance !== "undefined" ? performance.now() : Date.now();
      const dt = Math.min(0.05, Math.max(0.001, (nowPerf - lastPerf) / 1000));
      lastPerf = nowPerf;

      const ms = elapsedRef.current;
      const timelineSec = (ms / 1000) / (durScale > 0 ? durScale : 1);
      const realSec = ms / 1000;

      if (!reducedMotion) {
        skyMat.uniforms.uTime.value = realSec;
        skyMat.uniforms.uFadeIn.value = Math.min(1, 0.65 + (timelineSec / 1.4) * 0.35);
        starMat.uniforms.uTime.value = realSec;
        fgStream.mat.uniforms.uTime.value = realSec;
        bgStream.mat.uniforms.uTime.value = realSec;
        latStream.mat.uniforms.uTime.value = realSec;

        nebulaClouds.rotation.y += dt * 0.08;
        galaxyStars.rotation.y += dt * 0.1;
        galaxyGroup.rotation.z = Math.sin(realSec * 0.2) * 0.04;

        waveMatA.uniforms.uTime.value = realSec;
        waveMatB.uniforms.uTime.value = realSec * 0.85;

        const updateStream = (
          s: typeof fgStream,
          curveStrength: number,
        ) => {
          const attr = s.geom.getAttribute("position") as THREE.BufferAttribute;
          const [zMin, zMax] = s.zBounds;
          for (let i = 0; i < s.count; i++) {
            let x = attr.getX(i) + s.vel[i * 3] * dt;
            let y = attr.getY(i) + (s.vel[i * 3 + 1] + Math.sin(realSec + i) * curveStrength) * dt;
            let z = attr.getZ(i) + s.vel[i * 3 + 2] * dt;

            if (z > zMax) z = zMin;
            if (z < zMin) z = zMax;
            if (x > 9.5) x = -9.5;
            if (x < -9.5) x = 9.5;
            if (y > 6.0) y = -6.0;
            if (y < -6.0) y = 6.0;

            attr.setXYZ(i, x, y, z);
          }
          attr.needsUpdate = true;
        };

        updateStream(fgStream, 0.02);
        updateStream(bgStream, 0.015);
        updateStream(latStream, 0.14);

        for (const f of [] as never[]) void f;
      }

      // ── 19-SECOND FIVE-STAGE CHOREOGRAPHY ───────────────────────────────────
      // Stage 01 (0–2s):   Galaxy intro only
      // Stage 02 (2–5s):   Human emerges cleanly + chest heart illuminates + orbital ring forms
      // Stage 03 (5–10s):  Ring expands & particles orbit while cards enter 1-by-1
      // Stage 04 (10–15s): Full orbital showcase + heroic human animation
      // Stage 05 (15–19s): Human & ring fade into cosmos as MediNexus AI logo reveals
      let charAlpha = 0;
      let assemble = 0;
      let neuralBoost = 0;
      let ringScale = 0.72;
      let ringParticleAlpha = 0;
      let rotY = 0;

      if (timelineSec < 1.8) {
        charAlpha = 0;
      } else if (timelineSec < 4.3) {
        const p = (timelineSec - 1.8) / 2.5;
        const ease = 1 - Math.pow(1 - p, 2.5);
        charAlpha = Math.min(1, p * 2.0);
        assemble = ease;
        neuralBoost = ease;
        ringScale = 0.72 + ease * 0.28;
        ringParticleAlpha = ease * 0.8;
        aiCharacter.root.position.y = 0.06 + ease * 0.16;
        aiCharacter.root.scale.setScalar(0.92 + ease * 0.08);
      } else if (timelineSec < 15.6) {
        charAlpha = 1;
        assemble = 1;
        neuralBoost = 0.94 + 0.06 * Math.sin(realSec * 3.0);
        const expandP = Math.min(1, (timelineSec - 4.3) / 2.8);
        ringScale = 1.0 + expandP * 0.14;
        ringParticleAlpha = 0.9;
        aiCharacter.root.position.y = 0.22 + Math.sin(realSec * 1.4) * 0.025;
        aiCharacter.root.scale.setScalar(1.0);
        // Keep exact heroic reference front pose with ultra-subtle breathing micro-sway
        rotY = Math.sin(realSec * 0.45) * 0.06;
      } else {
        const fadeP = Math.min(1, (timelineSec - 15.6) / 1.0);
        charAlpha = 1 - fadeP;
        assemble = 1;
        neuralBoost = 1 - fadeP;
        ringScale = 1.14 + fadeP * 0.12;
        ringParticleAlpha = (1 - fadeP) * 0.9;
        rotY = Math.sin(realSec * 0.45) * 0.06 * (1 - fadeP);
        aiCharacter.root.position.y = 0.22 + fadeP * 0.2;
      }

      // Update curved 3D orbital energy trail particles around human
      const rpAttr = rpGeom.getAttribute("position") as THREE.BufferAttribute;
      for (let i = 0; i < ringParticleCount; i++) {
        if (!reducedMotion) rpAngle[i] += dt * rpSpeed[i];
        const a = rpAngle[i];
        const rX = 3.1 * ringScale;
        const rZ = 1.55 * ringScale;
        rpAttr.setXYZ(i, Math.sin(a) * rX, -0.35 + Math.cos(a) * 0.52, Math.cos(a) * rZ - 0.1);
      }
      rpAttr.needsUpdate = true;
      rpMat.opacity = ringParticleAlpha;

      aiCharacter.setState(realSec, charAlpha, assemble, neuralBoost, ringScale);
      aiCharacter.root.rotation.y = rotY;
      aiCharacter.baseRings.rotation.y = realSec * 0.65;
      aiCharacter.sparks.rotation.y = -realSec * 0.38;

      skyMat.uniforms.uDimCenter.value =
        timelineSec > 15.4 ? Math.min(1, (timelineSec - 15.4) / 1.0) : 0;

      if (!reducedMotion) {
        const liveAspect = camera.aspect || 1;
        const baseZ = getBaseCamZ(liveAspect);
        const stagePullBack =
          timelineSec >= 4.3 && timelineSec <= 15.8
            ? Math.sin(((timelineSec - 4.3) / 11.5) * Math.PI) * 0.3
            : 0;
        camera.position.z = baseZ + stagePullBack;
        camera.position.y =
          (liveAspect < 0.85 ? 0.08 : 0.18) + Math.sin(realSec * 0.45) * 0.05;
        camera.position.x = Math.sin(realSec * 0.3) * 0.08;
        camera.lookAt(0, liveAspect < 0.85 ? -0.04 : 0.1, 0);
      }

      renderer.render(scene, camera);

      if (ms < durationMs - 100) {
        frameId = window.requestAnimationFrame(renderLoop);
      }
    };

    renderer.render(scene, camera);
    frameId = window.requestAnimationFrame(renderLoop);

    return () => {
      window.cancelAnimationFrame(frameId);
      window.removeEventListener("resize", onResize);
      domCanvas.removeEventListener("webglcontextlost", handleContextLost);
      scene.traverse((obj) => {
        if (
          obj instanceof THREE.Mesh ||
          obj instanceof THREE.Points ||
          obj instanceof THREE.Line ||
          obj instanceof THREE.Sprite
        ) {
          obj.geometry?.dispose();
          if (Array.isArray(obj.material)) {
            obj.material.forEach((m) => m.dispose());
          } else {
            obj.material?.dispose();
          }
        }
      });
      galaxyBackdropTex.dispose();
      humanFrontTex.dispose();
      glowTex.dispose();
      nebulaTex.dispose();
      orbTex.dispose();
      renderer.dispose();
      if (domCanvas.parentNode === container) {
        container.removeChild(domCanvas);
      }
    };
  }, [durationMs, elapsedRef, reducedMotion]);

  return (
    <div
      aria-hidden="true"
      className="pointer-events-none fixed inset-0 h-full w-full overflow-hidden bg-[#07000F]"
    >
      {/* Pre-rendered immediate cosmic spiral layer ensures zero blank initial frame at 0.0s & clean fallback if WebGL fails */}
      <div
        className="absolute inset-0 bg-cover bg-center opacity-85"
        style={{ backgroundImage: "url('/images/loading-cosmos-galaxy.webp')" }}
      />
      {!webglFailed && (
        <div
          ref={containerRef}
          className="relative h-full w-full"
        />
      )}
    </div>
  );
}
