"use client";
import Link from "next/link";
import { motion, useReducedMotion } from "framer-motion";
import { Activity, Building2, CalendarCheck, ScanLine, ShieldCheck } from "lucide-react";
import { linkButton } from "@/components/ui/button";
import { slideUp, stagger } from "@/lib/motion";

const floats = [
  { icon: ScanLine, title: "X-ray screening", text: "Chest X-ray · review pending", pos: "left-0 top-6" },
  { icon: CalendarCheck, title: "Appointment", text: "Tomorrow, 10:30 AM", pos: "right-0 top-20" },
  { icon: Building2, title: "Nearby hospital", text: "2.4 km · Emergency 24/7", pos: "left-6 bottom-24" },
  { icon: ShieldCheck, title: "Insurance", text: "Policy active", pos: "right-4 bottom-8" },
  { icon: Activity, title: "Health analytics", text: "Glucose trend steady", pos: "left-1/3 -bottom-2" },
];

export function Hero() {
  const reduce = useReducedMotion();
  return (
    <section className="container-page grid items-center gap-12 py-14 lg:grid-cols-[1.1fr_1fr] lg:py-20">
      <motion.div variants={stagger} initial="hidden" animate="show" className="space-y-6">
        <motion.h1 variants={slideUp} className="text-4xl font-bold leading-[1.1] sm:text-5xl">Your Complete AI-Powered Healthcare Ecosystem</motion.h1>
        <motion.p variants={slideUp} className="max-w-xl text-lg text-mist-600">
          AI-assisted medical analysis, doctor appointments, hospital discovery, medical records, insurance support and intelligent healthcare services in one connected platform.
        </motion.p>
        <motion.div variants={slideUp} className="flex flex-wrap gap-3">
          <Link href="/signup" className={linkButton("primary", "lg")}>Get Started</Link>
          <Link href="/find-doctor" className={linkButton("secondary", "lg")}>Find a Doctor</Link>
          <Link href="/hospitals" className={linkButton("secondary", "lg")}>Find Hospital</Link>
          <Link href="/#assistant" className={linkButton("ghost", "lg")}>Ask AI Assistant</Link>
        </motion.div>
      </motion.div>
      <div className="relative mx-auto h-[420px] w-full max-w-md" aria-hidden>
        <div className="absolute inset-x-8 inset-y-6 rounded-[32px] bg-gradient-to-br from-navy-900 to-navy-700" />
        <div className="absolute inset-x-8 inset-y-6 grid place-items-center">
          <svg viewBox="0 0 200 200" className="h-44 w-44 text-cyan-300">
            <circle cx="100" cy="64" r="26" fill="none" stroke="currentColor" strokeWidth="3" />
            <path d="M44 168c0-34 25-58 56-58s56 24 56 58" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" />
            <path d="M100 118v26M87 131h26" stroke="#14A8A0" strokeWidth="5" strokeLinecap="round" />
          </svg>
        </div>
        {floats.map((f, i) => (
          <motion.div key={f.title} className={`absolute ${f.pos} flex w-48 items-center gap-3 rounded-card border border-mist-200 bg-white p-3 shadow-card`}
            animate={reduce ? undefined : { y: [0, -6, 0] }} transition={{ duration: 4 + i * 0.4, repeat: Infinity, ease: "easeInOut" }}>
            <span className="grid h-9 w-9 shrink-0 place-items-center rounded-control bg-brand-50 text-brand-600"><f.icon className="h-5 w-5" /></span>
            <span className="min-w-0"><span className="block text-sm font-semibold leading-tight">{f.title}</span><span className="block truncate text-xs text-mist-600">{f.text}</span></span>
          </motion.div>
        ))}
      </div>
    </section>
  );
}
