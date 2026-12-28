"use client";

import React, { useEffect, useRef, useState, useCallback } from "react";
import Link from "next/link";
import { motion, AnimatePresence } from "framer-motion";
import {
  Volume2,
  VolumeX,
  X,
  Mail,
  Lock,
  ShieldCheck,
  CheckCircle2,
  Sparkles,
  LogIn,
} from "lucide-react";
import { loginUser } from "@/services/auth.service";
import { useAuthStore, roleToDashboardPath } from "@/store/auth-store";
import { useRouter } from "next/navigation";

interface CinematicIntroProps {
  onComplete?: () => void;
  autoRedirect?: boolean;
}

type SceneStage = "heartbeat" | "circulation" | "doctor" | "reassurance" | "logo" | "auth_settle";

export function CinematicIntro({
  onComplete,
  autoRedirect = true,
}: CinematicIntroProps) {
  const router = useRouter();
  const videoRef = useRef<HTMLVideoElement | null>(null);

  const [stage, setStage] = useState<SceneStage>("heartbeat");
  const [currentTime, setCurrentTime] = useState(0);
  const [duration, setDuration] = useState(35.0);
  const [isMuted, setIsMuted] = useState(false);
  const [autoplayBlocked, setAutoplayBlocked] = useState(false);
  const [hasReducedMotion, setHasReducedMotion] = useState(false);
  const [isSkipped, setIsSkipped] = useState(false);
  const [showForm, setShowForm] = useState(false);
  const [videoFailed, setVideoFailed] = useState(false);

  // Form State
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [rememberMe, setRememberMe] = useState(true);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [formError, setFormError] = useState("");

  const TOTAL_DURATION = 35.0;

  const stageImages: Record<SceneStage, string> = {
    heartbeat: "/images/intro/v35_scene1_heartbeat.jpg",
    circulation: "/images/intro/v35_scene2_bloodstream.jpg",
    doctor: "/images/intro/v35_scene3_stethoscope.jpg",
    reassurance: "/images/intro/v35_scene4_reassurance.jpg",
    logo: "/images/intro/v35_scene5_logo_reveal.jpg",
    auth_settle: "/images/intro/v35_scene6_login_transition.jpg",
  };

  // Fallback timer if video fails to load or decode
  useEffect(() => {
    if (!videoFailed || isSkipped) return;
    const interval = setInterval(() => {
      setCurrentTime((prev) => {
        const next = prev + 0.1;
        if (next >= TOTAL_DURATION) {
          clearInterval(interval);
          setShowForm(true);
          setStage("auth_settle");
          if (autoRedirect) {
            if (onComplete) onComplete();
            else router.push("/login");
          }
          return TOTAL_DURATION;
        }
        if (next < 6.5) setStage("heartbeat");
        else if (next < 13.0) setStage("circulation");
        else if (next < 20.0) setStage("doctor");
        else if (next < 26.5) setStage("reassurance");
        else if (next < 32.5) setStage("logo");
        else {
          setStage("auth_settle");
          setShowForm(true);
        }
        return next;
      });
    }, 100);
    return () => clearInterval(interval);
  }, [videoFailed, isSkipped, autoRedirect, onComplete, router, TOTAL_DURATION]);

  // Check reduced motion preference
  useEffect(() => {
    if (typeof window !== "undefined") {
      const mediaQuery = window.matchMedia("(prefers-reduced-motion: reduce)");
      if (mediaQuery.matches) {
        setHasReducedMotion(true);
        setShowForm(true);
        setStage("auth_settle");
        setCurrentTime(TOTAL_DURATION);
      }
    }
  }, [TOTAL_DURATION]);

  // Handle Autoplay & Sound Toggle
  useEffect(() => {
    const video = videoRef.current;
    if (!video || hasReducedMotion || isSkipped) return;

    video.muted = false;
    video
      .play()
      .then(() => {
        setIsMuted(false);
        setAutoplayBlocked(false);
      })
      .catch(() => {
        // Fall back to muted autoplay if browser restricts audio autoplay
        video.muted = true;
        setIsMuted(true);
        setAutoplayBlocked(true);
        video.play().catch(() => {});
      });
  }, [hasReducedMotion, isSkipped]);

  // Audio Toggle
  const toggleSound = useCallback((e?: React.MouseEvent) => {
    e?.stopPropagation();
    const video = videoRef.current;
    if (!video) return;

    if (video.muted) {
      video.muted = false;
      setIsMuted(false);
      setAutoplayBlocked(false);
    } else {
      video.muted = true;
      setIsMuted(true);
    }
  }, []);

  const handleGlobalInteraction = useCallback(() => {
    const video = videoRef.current;
    if (video && video.muted && autoplayBlocked) {
      video.muted = false;
      setIsMuted(false);
      setAutoplayBlocked(false);
    }
  }, [autoplayBlocked]);

  // Skip Intro
  const skipIntro = useCallback(() => {
    setIsSkipped(true);
    setShowForm(true);
    setStage("auth_settle");
    setCurrentTime(TOTAL_DURATION);
    if (videoRef.current) {
      videoRef.current.currentTime = TOTAL_DURATION;
      videoRef.current.pause();
    }
    if (autoRedirect) {
      if (onComplete) onComplete();
      else router.push("/login");
    }
  }, [autoRedirect, onComplete, router, TOTAL_DURATION]);

  // Keyboard shortcut (Escape to skip)
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.preventDefault();
        skipIntro();
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [skipIntro]);

  // Track video playback time
  const handleTimeUpdate = () => {
    const video = videoRef.current;
    if (!video) return;
    const time = video.currentTime;
    setCurrentTime(time);

    if (time < 6.5) {
      setStage("heartbeat");
    } else if (time < 13.0) {
      setStage("circulation");
    } else if (time < 20.0) {
      setStage("doctor");
    } else if (time < 26.5) {
      setStage("reassurance");
    } else if (time < 32.5) {
      setStage("logo");
    } else {
      setStage("auth_settle");
      setShowForm(true);
    }
  };

  const handleVideoEnded = () => {
    setShowForm(true);
    setStage("auth_settle");
    if (autoRedirect) {
      if (onComplete) onComplete();
      else router.push("/login");
    }
  };

  // Sign-In Handler
  const handleSignIn = async (e: React.FormEvent) => {
    e.preventDefault();
    setFormError("");
    setIsSubmitting(true);

    try {
      const session = await loginUser({ email, password });
      useAuthStore.getState().setSession(session);
      if (onComplete) onComplete();
      router.push(roleToDashboardPath(session.user?.role));
    } catch (err) {
      setFormError(err instanceof Error ? err.message : "Sign in failed. Please verify credentials.");
    } finally {
      setIsSubmitting(false);
    }
  };

  const sceneTitles: Record<SceneStage, string> = {
    heartbeat: "Scene 1 • Realistic Human Heartbeat",
    circulation: "Scene 2 • Blood Circulation Journey",
    doctor: "Scene 3 • Doctor Stethoscope Examination",
    reassurance: "Scene 4 • Reassurance & Human Connection",
    logo: "Scene 5 • MediNexus Logo Animation",
    auth_settle: "Scene 6 • Welcome to MediNexus Sign In",
  };

  return (
    <div
      onClick={handleGlobalInteraction}
      className="fixed inset-0 z-50 flex items-center justify-center overflow-y-auto bg-slate-950 font-sans select-none"
    >
      {/* 1. Main Continuous Cinematic Video Layer */}
      <div className="absolute inset-0 overflow-hidden">
        {videoFailed ? (
          <motion.div
            key={stage}
            initial={{ opacity: 0.8, scale: 1.02 }}
            animate={{ opacity: 1, scale: 1 }}
            transition={{ duration: 1.0 }}
            className="h-full w-full bg-cover bg-center"
            style={{ backgroundImage: `url(${stageImages[stage]})` }}
          />
        ) : (
          <video
            ref={videoRef}
            playsInline
            autoPlay
            muted={isMuted}
            preload="auto"
            poster="/images/intro/v35_scene1_heartbeat.jpg"
            onError={() => {
              console.warn("Video streaming fallback activated");
              setVideoFailed(true);
            }}
            onTimeUpdate={handleTimeUpdate}
            onLoadedMetadata={() => {
              if (videoRef.current) setDuration(videoRef.current.duration || TOTAL_DURATION);
            }}
            onEnded={handleVideoEnded}
            className="h-full w-full object-cover"
          >
            <source src="/videos/medinexus-intro.mp4" type="video/mp4" />
            <source src="/videos/medinexus-intro.webm" type="video/webm" />
          </video>
        )}

        {/* Ambient Dark-to-Light Cinematic Vignette Overlay */}
        <div className="pointer-events-none absolute inset-0 bg-gradient-to-t from-black/60 via-transparent to-black/50" />
      </div>

      {/* 2. Top HUD Controls: Brand, Audio, Skip */}
      <div className="absolute top-0 left-0 right-0 z-30 flex items-center justify-between p-4 md:p-6">
        {/* Brand Mark */}
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-2xl bg-slate-900/90 border border-cyan-400/50 text-cyan-400 backdrop-blur-md shadow-lg shadow-cyan-500/20">
            {/* Exact Original SVG mark */}
            <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" className="h-6 w-6">
              <rect width="64" height="64" rx="16" fill="#0A1A33"/>
              <path d="M12 46V18l20 20 20-20v28" fill="none" stroke="#22D3EE" strokeWidth="5" strokeLinejoin="round" strokeLinecap="round"/>
              <path d="M32 8v12M26 14h12" stroke="#0FB5A6" strokeWidth="4" strokeLinecap="round"/>
            </svg>
          </div>
          <div>
            <div className="text-sm font-black tracking-wider text-white">MEDINEXUS</div>
            <div className="text-[10px] font-medium tracking-widest text-cyan-300/80 uppercase">Ultra-Realistic Cinematic Intro</div>
          </div>
        </div>

        {/* Controls */}
        <div className="flex items-center gap-3">
          {/* Autoplay un-mute prompt pill */}
          <AnimatePresence>
            {autoplayBlocked && (
              <motion.button
                initial={{ opacity: 0, x: 10 }}
                animate={{ opacity: 1, x: 0 }}
                exit={{ opacity: 0, scale: 0.95 }}
                type="button"
                onClick={toggleSound}
                className="flex items-center gap-2 rounded-full border border-cyan-400/40 bg-cyan-950/80 px-3.5 py-1.5 text-xs font-semibold text-cyan-200 shadow-lg shadow-cyan-500/20 backdrop-blur-md hover:bg-cyan-900/90"
              >
                <VolumeX className="h-3.5 w-3.5 text-cyan-400 animate-pulse" />
                <span>Tap for Sound</span>
              </motion.button>
            )}
          </AnimatePresence>

          {/* Mute Toggle */}
          <button
            type="button"
            onClick={toggleSound}
            aria-label={isMuted ? "Unmute audio" : "Mute audio"}
            className="flex h-9 w-9 items-center justify-center rounded-full border border-white/20 bg-black/40 text-white backdrop-blur-md transition-all hover:bg-white/20 active:scale-95"
          >
            {isMuted ? <VolumeX className="h-4 w-4 text-slate-300" /> : <Volume2 className="h-4 w-4 text-cyan-300" />}
          </button>

          {/* Skip Intro */}
          <button
            type="button"
            onClick={skipIntro}
            className="group flex items-center gap-1.5 rounded-full border border-white/20 bg-black/40 px-3.5 py-1.5 text-xs font-semibold text-white backdrop-blur-md transition-all hover:border-white/40 hover:bg-white/20 active:scale-95"
          >
            <span>Skip to Sign In</span>
            <X className="h-3.5 w-3.5 transition-transform group-hover:rotate-90" />
          </button>
        </div>
      </div>

      {/* 3. Bottom HUD: Scene Badge & Interactive Progress Scrubber */}
      <div className="absolute bottom-0 left-0 right-0 z-30 p-4 md:p-6 pointer-events-none">
        <div className="mx-auto max-w-4xl space-y-2">
          {/* Scene Title Pill */}
          <div className="flex items-center justify-between text-xs font-medium text-white/80">
            <div className="inline-flex items-center gap-2 rounded-full border border-white/10 bg-black/50 px-3 py-1 backdrop-blur-md">
              <span className="relative flex h-2 w-2">
                <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-cyan-400 opacity-75"></span>
                <span className="relative inline-flex h-2 w-2 rounded-full bg-cyan-500"></span>
              </span>
              <span className="font-semibold text-cyan-200 tracking-wide">{sceneTitles[stage]}</span>
            </div>

            <div className="font-mono text-[11px] text-slate-300">
              {currentTime.toFixed(1)}s / {TOTAL_DURATION.toFixed(1)}s
            </div>
          </div>

          {/* Timeline Progress Bar */}
          <div className="h-1.5 w-full overflow-hidden rounded-full bg-white/15 backdrop-blur-sm">
            <motion.div
              className="h-full bg-gradient-to-r from-cyan-400 via-teal-400 to-white"
              style={{ width: `${Math.min(100, (currentTime / TOTAL_DURATION) * 100)}%` }}
            />
          </div>
        </div>
      </div>

      {/* 4. Scene 6: Interactive Live Auth Form Overlay (Transitions at 32.5s or on skip) */}
      <AnimatePresence>
        {showForm && (
          <motion.div
            initial={{ opacity: 0, scale: 0.96, y: 24 }}
            animate={{ opacity: 1, scale: 1, y: 0 }}
            exit={{ opacity: 0, scale: 0.96, y: -20 }}
            transition={{ duration: 0.65, ease: [0.16, 1, 0.3, 1] }}
            className="relative z-40 my-8 mx-4 w-full max-w-xl overflow-hidden rounded-3xl border border-slate-200/80 bg-white/95 p-6 shadow-2xl backdrop-blur-xl sm:p-8 md:p-10 text-slate-900"
          >
            <div className="text-center">
              <div className="mx-auto inline-flex items-center gap-2 rounded-full border border-cyan-500/20 bg-cyan-50 px-3 py-1 text-xs font-semibold text-cyan-800">
                <Sparkles className="h-3.5 w-3.5 text-cyan-600" />
                <span>Secure Healthcare Sign In</span>
              </div>
              <h2 className="mt-3 text-2xl font-black tracking-tight text-navy-900 sm:text-3xl">
                Welcome to MediNexus
              </h2>
              <p className="mt-1 text-xs sm:text-sm text-slate-600">
                Access your care plans, diagnostic intelligence, and secure health records.
              </p>
            </div>

            {formError && (
              <div className="mt-4 rounded-xl border border-red-200 bg-red-50 p-3 text-xs text-red-600 font-medium">
                {formError}
              </div>
            )}

            <form onSubmit={handleSignIn} className="mt-6 space-y-4">
              {/* Email */}
              <div>
                <label className="block text-xs font-bold uppercase tracking-wider text-slate-600">
                  Email Address
                </label>
                <div className="relative mt-1">
                  <Mail className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                  <input
                    type="email"
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="doctor@hospital.org or patient@medinexus.ai"
                    className="w-full rounded-xl border border-slate-200 bg-white pl-10 pr-4 py-2.5 text-sm text-slate-900 placeholder-slate-400 transition-all focus:border-cyan-500 focus:outline-none focus:ring-2 focus:ring-cyan-500/20"
                  />
                </div>
              </div>

              {/* Password */}
              <div>
                <label className="block text-xs font-bold uppercase tracking-wider text-slate-600">
                  Password
                </label>
                <div className="relative mt-1">
                  <Lock className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                  <input
                    type="password"
                    required
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="••••••••"
                    className="w-full rounded-xl border border-slate-200 bg-white pl-10 pr-4 py-2.5 text-sm text-slate-900 placeholder-slate-400 transition-all focus:border-cyan-500 focus:outline-none focus:ring-2 focus:ring-cyan-500/20"
                  />
                </div>
              </div>

              <div className="flex items-center justify-between text-xs">
                <label className="flex items-center gap-2 text-slate-600 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={rememberMe}
                    onChange={(e) => setRememberMe(e.target.checked)}
                    className="h-3.5 w-3.5 rounded border-slate-300 text-cyan-600 focus:ring-cyan-500"
                  />
                  <span>Remember this device</span>
                </label>
                <Link href="/forgot-password" className="font-semibold text-cyan-700 hover:text-cyan-800">
                  Forgot password?
                </Link>
              </div>

              {/* Submit Button */}
              <button
                type="submit"
                disabled={isSubmitting}
                className="mt-2 flex w-full items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-navy-900 via-cyan-900 to-teal-brand py-3 text-sm font-bold text-white shadow-lg shadow-cyan-950/25 transition-all hover:shadow-xl hover:shadow-cyan-900/35 active:scale-[0.99] disabled:opacity-60"
              >
                <LogIn className="h-4 w-4" />
                <span>{isSubmitting ? "Signing in..." : "Sign In to MediNexus"}</span>
              </button>

              {/* Direct Link to Sign Up */}
              <div className="pt-2 text-center text-xs text-slate-500">
                Don&apos;t have an account yet?{" "}
                <Link
                  href="/signup"
                  className="font-bold text-cyan-700 hover:text-cyan-800 underline underline-offset-2"
                >
                  Create an account
                </Link>
              </div>

              {/* Compliance & Security Badges */}
              <div className="mt-4 flex items-center justify-center gap-4 pt-3 border-t border-slate-100 text-[11px] text-slate-400">
                <div className="flex items-center gap-1.5">
                  <ShieldCheck className="h-3.5 w-3.5 text-teal-600" />
                  <span>HIPAA & FHIR Ready</span>
                </div>
                <div className="flex items-center gap-1.5">
                  <CheckCircle2 className="h-3.5 w-3.5 text-teal-600" />
                  <span>256-Bit SSL Encrypted</span>
                </div>
              </div>
            </form>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
