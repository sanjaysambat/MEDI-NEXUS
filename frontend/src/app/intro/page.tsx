"use client";

import React, { useEffect, useRef, useState, useCallback } from "react";
import Link from "next/link";
import { Play, Pause, RotateCcw, Volume2, VolumeX, Maximize2, ArrowRight, Shield, Activity, Sparkles } from "lucide-react";

export default function CinematicIntroPage() {
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const audioCtxRef = useRef<AudioContext | null>(null);

  const [isPlaying, setIsPlaying] = useState(false);
  const [currentTime, setCurrentTime] = useState(0);
  const [duration, setDuration] = useState(8.0);
  const [isMuted, setIsMuted] = useState(false);
  const [hasStartedAudio, setHasStartedAudio] = useState(false);
  const [activeScene, setActiveScene] = useState(1);

  // Procedural Web Audio Sound Engine
  const initAudio = useCallback(() => {
    if (audioCtxRef.current) return;
    try {
      const AudioCtx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
      audioCtxRef.current = new AudioCtx();
    } catch {
      // Audio not supported or blocked
    }
  }, []);

  const playHeartbeat = useCallback((time: number, strong: boolean = true) => {
    const ctx = audioCtxRef.current;
    if (!ctx || isMuted || ctx.state !== "running") return;

    // Dual-phase cardiac impulse (lub-dub)
    const osc1 = ctx.createOscillator();
    const gain1 = ctx.createGain();
    const filter1 = ctx.createBiquadFilter();

    osc1.type = "sine";
    osc1.frequency.setValueAtTime(strong ? 58 : 46, time);
    osc1.frequency.exponentialRampToValueAtTime(26, time + 0.12);

    filter1.type = "lowpass";
    filter1.frequency.setValueAtTime(140, time);

    gain1.gain.setValueAtTime(0.001, time);
    gain1.gain.exponentialRampToValueAtTime(strong ? 0.38 : 0.22, time + 0.02);
    gain1.gain.exponentialRampToValueAtTime(0.0001, time + 0.16);

    osc1.connect(filter1);
    filter1.connect(gain1);
    gain1.connect(ctx.destination);

    osc1.start(time);
    osc1.stop(time + 0.17);

    // Second beat (diastolic snap: dub)
    const t2 = time + 0.14;
    const osc2 = ctx.createOscillator();
    const gain2 = ctx.createGain();
    const filter2 = ctx.createBiquadFilter();

    osc2.type = "sine";
    osc2.frequency.setValueAtTime(strong ? 64 : 52, t2);
    osc2.frequency.exponentialRampToValueAtTime(32, t2 + 0.11);

    filter2.type = "lowpass";
    filter2.frequency.setValueAtTime(160, t2);

    gain2.gain.setValueAtTime(0.001, t2);
    gain2.gain.exponentialRampToValueAtTime(strong ? 0.26 : 0.16, t2 + 0.02);
    gain2.gain.exponentialRampToValueAtTime(0.0001, t2 + 0.14);

    osc2.connect(filter2);
    filter2.connect(gain2);
    gain2.connect(ctx.destination);

    osc2.start(t2);
    osc2.stop(t2 + 0.15);
  }, [isMuted]);

  const playLogoShimmer = useCallback((time: number) => {
    const ctx = audioCtxRef.current;
    if (!ctx || isMuted || ctx.state !== "running") return;

    // Resonant crystalline shimmer chord (C-sharp minor ethereal)
    const freqs = [277.18, 329.63, 415.30, 554.37, 830.61];
    freqs.forEach((freq, idx) => {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = "sine";
      osc.frequency.setValueAtTime(freq, time);

      gain.gain.setValueAtTime(0.0001, time);
      gain.gain.linearRampToValueAtTime(0.07 / (idx + 1), time + 0.3 + idx * 0.06);
      gain.gain.exponentialRampToValueAtTime(0.0001, time + 2.2);

      osc.connect(gain);
      gain.connect(ctx.destination);

      osc.start(time);
      osc.stop(time + 2.3);
    });
  }, [isMuted]);

  // Audio heartbeat scheduler
  useEffect(() => {
    if (!isPlaying || isMuted) return;
    initAudio();
    const ctx = audioCtxRef.current;
    if (ctx && ctx.state === "suspended") {
      ctx.resume().catch(() => {});
    }

    const interval = setInterval(() => {
      if (!videoRef.current || videoRef.current.paused) return;
      const t = videoRef.current.currentTime;
      if (t >= 0.8 && t < 6.4) {
        if (ctx) playHeartbeat(ctx.currentTime, t >= 1.5);
      }
    }, 800);

    return () => clearInterval(interval);
  }, [isPlaying, isMuted, initAudio, playHeartbeat]);

  // Monitor time & scenes
  const handleTimeUpdate = () => {
    if (!videoRef.current) return;
    const t = videoRef.current.currentTime;
    setCurrentTime(t);

    if (t < 1.5) setActiveScene(1);
    else if (t < 3.2) setActiveScene(2);
    else if (t < 5.4) setActiveScene(3);
    else if (t < 6.8) setActiveScene(4);
    else {
      setActiveScene(5);
      if (!hasStartedAudio && audioCtxRef.current) {
        playLogoShimmer(audioCtxRef.current.currentTime);
        setHasStartedAudio(true);
      }
    }
  };

  const togglePlay = () => {
    initAudio();
    if (audioCtxRef.current && audioCtxRef.current.state === "suspended") {
      audioCtxRef.current.resume().catch(() => {});
    }
    if (videoRef.current) {
      if (videoRef.current.paused) {
        videoRef.current.play().then(() => setIsPlaying(true)).catch(() => {});
      } else {
        videoRef.current.pause();
        setIsPlaying(false);
      }
    }
  };

  const restartVideo = () => {
    if (videoRef.current) {
      videoRef.current.currentTime = 0;
      setHasStartedAudio(false);
      videoRef.current.play().then(() => setIsPlaying(true)).catch(() => {});
    }
  };

  const toggleMute = () => {
    setIsMuted(!isMuted);
    if (!isMuted && audioCtxRef.current) {
      audioCtxRef.current.suspend().catch(() => {});
    } else if (isMuted && audioCtxRef.current) {
      audioCtxRef.current.resume().catch(() => {});
    }
  };

  const toggleFullScreen = () => {
    if (!document.fullscreenElement) {
      document.documentElement.requestFullscreen().catch(() => {});
    } else {
      document.exitFullscreen().catch(() => {});
    }
  };

  // Autoplay attempt on mount
  useEffect(() => {
    const v = videoRef.current;
    if (v) {
      v.play()
        .then(() => setIsPlaying(true))
        .catch(() => {
          // Autoplay was prevented
          setIsPlaying(false);
        });
    }
  }, []);

  const scenes = [
    { id: 1, title: "Emergence of Life", time: "0.0s – 1.5s", desc: "Atmospheric navy particles & faint vital glow" },
    { id: 2, title: "The Human Heart", time: "1.5s – 3.2s", desc: "3D anatomical heart with bioluminescent cardiac pulse" },
    { id: 3, title: "Connected Ecosystem", time: "3.2s – 5.4s", desc: "6 healthcare hubs synchronized via neural pathways" },
    { id: 4, title: "Intelligence Reveal", time: "5.4s – 6.8s", desc: "Coordinated energetic convergence into hero framing" },
    { id: 5, title: "Brand Settle & Logo", time: "6.8s – 8.0s", desc: "MediNexus AI reveal with specular light sweep" },
  ];

  return (
    <div className="relative min-h-screen w-full bg-[#020817] text-white flex flex-col items-center justify-between overflow-hidden selection:bg-cyan-500/30">
      {/* Background ambient lighting */}
      <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_80%_60%_at_50%_-10%,_rgba(6,182,212,0.18),transparent_60%)]" />
      <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_60%_50%_at_50%_110%,_rgba(14,165,233,0.12),transparent_70%)]" />

      {/* Top Header Bar */}
      <header className="relative z-20 w-full max-w-7xl px-6 py-4 flex items-center justify-between border-b border-cyan-950/40 backdrop-blur-md">
        <div className="flex items-center gap-3">
          <div className="h-9 w-9 rounded-xl bg-gradient-to-tr from-cyan-500 to-teal-400 p-0.5 shadow-[0_0_20px_rgba(34,211,238,0.4)]">
            <div className="h-full w-full rounded-[10px] bg-[#020817] flex items-center justify-center font-bold text-cyan-300">
              M
            </div>
          </div>
          <div>
            <h1 className="text-base font-semibold tracking-tight text-white flex items-center gap-2">
              MediNexus AI <span className="text-[10px] uppercase font-mono px-2 py-0.5 rounded-full bg-cyan-950 border border-cyan-800 text-cyan-300">Cinematic 4K</span>
            </h1>
            <p className="text-xs text-slate-400 font-mono">1920x1080 @ 60 FPS • Continuous Medical Sequence</p>
          </div>
        </div>

        <div className="flex items-center gap-3">
          <Link
            href="/login"
            className="flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-medium text-cyan-300 hover:text-white bg-cyan-950/60 hover:bg-cyan-900/60 border border-cyan-700/40 transition-all shadow-[0_0_15px_rgba(6,182,212,0.15)]"
          >
            <span>Enter Platform</span>
            <ArrowRight className="h-3.5 w-3.5" />
          </Link>
        </div>
      </header>

      {/* Main Video Viewport Container */}
      <main className="relative z-10 w-full max-w-6xl px-4 my-auto flex flex-col items-center justify-center">
        <div className="relative w-full aspect-video rounded-2xl overflow-hidden shadow-[0_0_80px_rgba(6,182,212,0.22)] border border-cyan-500/25 bg-black group">
          <video
            ref={videoRef}
            src="/videos/medinexus-cinematic-intro.mp4"
            className="w-full h-full object-cover cursor-pointer"
            playsInline
            muted={isMuted}
            onTimeUpdate={handleTimeUpdate}
            onEnded={() => setIsPlaying(false)}
            onClick={togglePlay}
          />

          {/* Interactive Play Overlay when Paused */}
          {!isPlaying && (
            <div
              onClick={togglePlay}
              className="absolute inset-0 bg-black/40 backdrop-blur-[2px] flex items-center justify-center cursor-pointer transition-all"
            >
              <div className="h-20 w-20 rounded-full bg-cyan-500/20 border border-cyan-400/50 flex items-center justify-center shadow-[0_0_40px_rgba(34,211,238,0.5)] group-hover:scale-110 transition-transform">
                <Play className="h-8 w-8 text-cyan-200 fill-cyan-200 ml-1" />
              </div>
            </div>
          )}

          {/* Live Cinematic Watermark / State Badge */}
          <div className="absolute top-4 left-4 pointer-events-none flex items-center gap-2 px-3 py-1 rounded-full bg-black/60 backdrop-blur-md border border-cyan-500/30 text-[11px] text-cyan-300">
            <span className="h-2 w-2 rounded-full bg-cyan-400 animate-pulse shadow-[0_0_8px_#22d3ee]" />
            <span>SCENE {activeScene}: {scenes[activeScene - 1]?.title.toUpperCase()}</span>
          </div>

          {/* HUD Player Controls Bar */}
          <div className="absolute bottom-0 inset-x-0 p-4 bg-gradient-to-t from-black/90 via-black/40 to-transparent flex flex-col gap-2">
            {/* Progress Scrubber */}
            <div
              className="relative w-full h-1.5 bg-slate-800/80 rounded-full overflow-hidden cursor-pointer group/bar"
              onClick={(e) => {
                const rect = e.currentTarget.getBoundingClientRect();
                const pos = (e.clientX - rect.left) / rect.width;
                if (videoRef.current) {
                  videoRef.current.currentTime = pos * 8.0;
                }
              }}
            >
              <div
                className="h-full bg-gradient-to-r from-teal-400 via-cyan-400 to-sky-300 shadow-[0_0_10px_#22d3ee]"
                style={{ width: `${(currentTime / 8.0) * 100}%` }}
              />
            </div>

            {/* Controls row */}
            <div className="flex items-center justify-between text-xs text-slate-300">
              <div className="flex items-center gap-3">
                <button
                  onClick={togglePlay}
                  className="p-1.5 rounded-lg hover:bg-white/10 text-white transition-colors"
                  title={isPlaying ? "Pause" : "Play"}
                >
                  {isPlaying ? <Pause className="h-4 w-4" /> : <Play className="h-4 w-4 fill-white" />}
                </button>

                <button
                  onClick={restartVideo}
                  className="p-1.5 rounded-lg hover:bg-white/10 text-white transition-colors"
                  title="Replay from Beginning"
                >
                  <RotateCcw className="h-4 w-4" />
                </button>

                <button
                  onClick={toggleMute}
                  className="p-1.5 rounded-lg hover:bg-white/10 text-white transition-colors flex items-center gap-1.5"
                  title={isMuted ? "Unmute Audio" : "Mute Audio"}
                >
                  {isMuted ? <VolumeX className="h-4 w-4 text-red-400" /> : <Volume2 className="h-4 w-4 text-cyan-300" />}
                  <span className="text-[11px] font-mono">{isMuted ? "MUTED" : "SYNTH SOUND"}</span>
                </button>

                <span className="font-mono text-cyan-200/80 text-[11px]">
                  {currentTime.toFixed(2)}s / 8.00s
                </span>
              </div>

              <div className="flex items-center gap-2">
                <button
                  onClick={toggleFullScreen}
                  className="p-1.5 rounded-lg hover:bg-white/10 text-white transition-colors"
                  title="Full Screen"
                >
                  <Maximize2 className="h-4 w-4" />
                </button>
              </div>
            </div>
          </div>
        </div>

        {/* 5-Stage Storyboard & Scene Timeline Tracker */}
        <div className="w-full mt-6 grid grid-cols-5 gap-2.5">
          {scenes.map((s) => {
            const isActive = activeScene === s.id;
            return (
              <div
                key={s.id}
                onClick={() => {
                  const targetTime = s.id === 1 ? 0 : s.id === 2 ? 1.5 : s.id === 3 ? 3.2 : s.id === 4 ? 5.4 : 6.8;
                  if (videoRef.current) {
                    videoRef.current.currentTime = targetTime;
                    if (videoRef.current.paused) videoRef.current.play().then(() => setIsPlaying(true)).catch(() => {});
                  }
                }}
                className={`relative p-3 rounded-xl border transition-all cursor-pointer ${
                  isActive
                    ? "bg-cyan-950/60 border-cyan-400 shadow-[0_0_20px_rgba(6,182,212,0.25)]"
                    : "bg-slate-900/40 border-slate-800/80 hover:border-slate-700 text-slate-400"
                }`}
              >
                <div className="flex items-center justify-between text-[11px] font-mono mb-1">
                  <span className={isActive ? "text-cyan-300 font-bold" : "text-slate-500"}>SCENE {s.id}</span>
                  <span className="text-[10px] text-slate-400">{s.time}</span>
                </div>
                <h2 className={`text-xs font-semibold leading-tight line-clamp-1 ${isActive ? "text-white" : "text-slate-300"}`}>
                  {s.title}
                </h2>
                <p className="text-[11px] text-slate-400 mt-1 line-clamp-1 leading-snug">
                  {s.desc}
                </p>
              </div>
            );
          })}
        </div>
      </main>

      {/* Footer Info */}
      <footer className="relative z-20 w-full max-w-7xl px-6 py-4 flex items-center justify-between text-xs text-slate-500 border-t border-cyan-950/30">
        <div>
          MediNexus AI • Master Preview Visual Reference • Dark Navy & Teal Palette
        </div>
        <div className="flex items-center gap-4">
          <a
            href="/videos/medinexus-cinematic-intro.mp4"
            download
            className="hover:text-cyan-400 transition-colors underline decoration-cyan-800"
          >
            Download Direct MP4 (14.8 MB)
          </a>
        </div>
      </footer>
    </div>
  );
}
