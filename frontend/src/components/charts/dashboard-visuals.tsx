"use client";

import React, { useId } from "react";
import Link from "next/link";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { ArrowRight, Sparkles } from "lucide-react";
import { cn } from "@/lib/utils";

export interface VioletSeriesPoint {
  name: string;
  value: number;
}

/**
 * Smooth gradient area chart matching the Purple-Violet reference analytics widgets.
 */
export function PurpleAreaSplineChart({
  data,
  valueLabel = "Count",
  heightClass = "h-52",
}: {
  data: VioletSeriesPoint[];
  valueLabel?: string;
  heightClass?: string;
}) {
  const gradId = useId();
  return (
    <div className={cn("w-full", heightClass)}>
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={data} margin={{ left: -18, right: 10, top: 8, bottom: 0 }}>
          <defs>
            <linearGradient id={gradId} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#7000D8" stopOpacity={0.35} />
              <stop offset="65%" stopColor="#C8A2FF" stopOpacity={0.14} />
              <stop offset="100%" stopColor="#FFFFFF" stopOpacity={0} />
            </linearGradient>
          </defs>
          <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#EDE2FF" />
          <XAxis dataKey="name" stroke="#6E5E8F" fontSize={11} tickLine={false} axisLine={false} />
          <YAxis
            stroke="#6E5E8F"
            fontSize={11}
            tickLine={false}
            axisLine={false}
            allowDecimals={false}
          />
          <Tooltip
            contentStyle={{
              backgroundColor: "rgba(255, 255, 255, 0.96)",
              borderRadius: "12px",
              border: "1px solid #DEC8FF",
              boxShadow: "0 10px 26px rgba(112, 0, 216, 0.14)",
              fontSize: "12px",
              color: "#17132B",
            }}
            formatter={(val: number) => [val, valueLabel]}
          />
          <Area
            type="monotone"
            dataKey="value"
            stroke="#7000D8"
            strokeWidth={2.5}
            fill={`url(#${gradId})`}
            activeDot={{ r: 5, fill: "#9400FF", stroke: "#FFFFFF", strokeWidth: 2 }}
          />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}

/**
 * Rounded violet bar chart for diagnostic volumes, modality breakdowns, and claim pipelines.
 */
export function PurpleRoundedBarChart({
  data,
  valueLabel = "Total",
  heightClass = "h-52",
}: {
  data: VioletSeriesPoint[];
  valueLabel?: string;
  heightClass?: string;
}) {
  const gradId = useId();
  return (
    <div className={cn("w-full", heightClass)}>
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} margin={{ left: -18, right: 10, top: 8, bottom: 0 }}>
          <defs>
            <linearGradient id={gradId} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#9400FF" />
              <stop offset="100%" stopColor="#5B0BA3" />
            </linearGradient>
          </defs>
          <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#EDE2FF" />
          <XAxis dataKey="name" stroke="#6E5E8F" fontSize={11} tickLine={false} axisLine={false} />
          <YAxis
            stroke="#6E5E8F"
            fontSize={11}
            tickLine={false}
            axisLine={false}
            allowDecimals={false}
          />
          <Tooltip
            contentStyle={{
              backgroundColor: "rgba(255, 255, 255, 0.96)",
              borderRadius: "12px",
              border: "1px solid #DEC8FF",
              boxShadow: "0 10px 26px rgba(112, 0, 216, 0.14)",
              fontSize: "12px",
              color: "#17132B",
            }}
            formatter={(val: number) => [val, valueLabel]}
          />
          <Bar dataKey="value" fill={`url(#${gradId})`} radius={[8, 8, 2, 2]} maxBarSize={36} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

/**
 * Circular SVG progress/donut indicator styled in Royal Purple & Electric Violet.
 */
export function VioletDonutGauge({
  percentage,
  centerValue,
  centerLabel,
  size = 112,
}: {
  percentage: number;
  centerValue: string | number;
  centerLabel: string;
  size?: number;
}) {
  const clamped = Math.max(0, Math.min(100, percentage));
  const strokeWidth = 10;
  const radius = (size - strokeWidth) / 2;
  const circumference = 2 * Math.PI * radius;
  const offset = circumference - (clamped / 100) * circumference;
  const gradId = useId();

  return (
    <div className="relative inline-flex items-center justify-center shrink-0" style={{ width: size, height: size }}>
      <svg width={size} height={size} className="-rotate-90">
        <defs>
          <linearGradient id={gradId} x1="0%" y1="0%" x2="100%" y2="100%">
            <stop offset="0%" stopColor="#4B0082" />
            <stop offset="55%" stopColor="#7000D8" />
            <stop offset="100%" stopColor="#C026D3" />
          </linearGradient>
        </defs>
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke="#EDE2FF"
          strokeWidth={strokeWidth}
        />
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke={`url(#${gradId})`}
          strokeWidth={strokeWidth}
          strokeLinecap="round"
          strokeDasharray={circumference}
          strokeDashoffset={offset}
          className="transition-all duration-500"
        />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center text-center">
        <span className="text-lg font-extrabold text-[#17132B] tabular-nums leading-none">
          {centerValue}
        </span>
        <span className="mt-1 text-[10px] font-semibold uppercase tracking-wide text-[#6B5B8E]">
          {centerLabel}
        </span>
      </div>
    </div>
  );
}

/**
 * Horizontal violet gradient progress bar for capacities, modality utilization, and distributions.
 */
export function VioletProgressRow({
  label,
  valueLabel,
  percentage,
}: {
  label: string;
  valueLabel: string | number;
  percentage: number;
}) {
  const clamped = Math.max(0, Math.min(100, percentage));
  return (
    <div className="space-y-1.5">
      <div className="flex items-center justify-between text-xs">
        <span className="font-semibold text-[#2E1065]">{label}</span>
        <span className="font-bold text-[#4B0082] tabular-nums">{valueLabel}</span>
      </div>
      <div className="h-2 w-full overflow-hidden rounded-full bg-[#EDE2FF]">
        <div
          className="h-full rounded-full bg-gradient-to-r from-[#5B0BA3] via-[#7000D8] to-[#9400FF] transition-all duration-500"
          style={{ width: `${clamped}%` }}
        />
      </div>
    </div>
  );
}

/**
 * Abstract AI Clinical / Operational Insights panel matching the bottom-card gradient banner.
 */
export function AiInsightCard({
  title,
  description,
  href,
  ctaLabel,
}: {
  title: string;
  description: string;
  href?: string;
  ctaLabel?: string;
}) {
  return (
    <div className="flex flex-col gap-3 rounded-2xl border border-purple-300/75 bg-gradient-to-r from-[#F3E8FF] via-[#EDE2FF] to-[#FAF5FF] p-4 shadow-[0_8px_24px_rgba(112,0,216,0.08)] sm:flex-row sm:items-center sm:justify-between">
      <div className="flex items-start gap-3 min-w-0">
        <span className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-gradient-to-br from-[#5B0BA3] via-[#7000D8] to-[#9400FF] text-white shadow-sm">
          <Sparkles className="h-5 w-5" aria-hidden />
        </span>
        <div className="min-w-0">
          <p className="text-xs font-bold uppercase tracking-wider text-[#5B0BA3]">{title}</p>
          <p className="mt-0.5 text-xs leading-relaxed text-[#2E1065]">{description}</p>
        </div>
      </div>
      {href && ctaLabel && (
        <Link
          href={href}
          className="inline-flex shrink-0 items-center justify-center gap-1.5 rounded-full bg-gradient-to-r from-[#5B0BA3] via-[#7000D8] to-[#9400FF] px-4 py-2 text-xs font-bold text-white shadow-[0_6px_16px_rgba(112,0,216,0.28)] transition hover:brightness-105"
        >
          <span>{ctaLabel}</span>
          <ArrowRight className="h-3.5 w-3.5" />
        </Link>
      )}
    </div>
  );
}
