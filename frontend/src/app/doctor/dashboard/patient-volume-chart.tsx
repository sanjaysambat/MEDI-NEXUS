"use client";

import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

export interface VolumeDataPoint {
  name: string;
  patients: number;
}

export function PatientVolumeChart({ data }: { data: VolumeDataPoint[] }) {
  return (
    <ResponsiveContainer width="100%" height="100%">
      <AreaChart data={data} margin={{ left: -16, right: 8, top: 8, bottom: 0 }}>
        <defs>
          <linearGradient id="doctorVolumeGradient" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#7000D8" stopOpacity={0.35} />
            <stop offset="65%" stopColor="#C8A2FF" stopOpacity={0.14} />
            <stop offset="100%" stopColor="#FFFFFF" stopOpacity={0} />
          </linearGradient>
        </defs>
        <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#EDE2FF" />
        <XAxis dataKey="name" stroke="#6E5E8F" fontSize={12} tickLine={false} axisLine={false} />
        <YAxis stroke="#6E5E8F" fontSize={12} tickLine={false} axisLine={false} allowDecimals={false} />
        <Tooltip
          contentStyle={{
            backgroundColor: "rgba(255, 255, 255, 0.96)",
            borderRadius: "12px",
            border: "1px solid #DEC8FF",
            boxShadow: "0 10px 24px rgba(112, 0, 216, 0.14)",
          }}
        />
        <Area
          type="monotone"
          dataKey="patients"
          stroke="#7000D8"
          strokeWidth={2.5}
          fill="url(#doctorVolumeGradient)"
          activeDot={{ r: 5, fill: "#9400FF", stroke: "#FFFFFF", strokeWidth: 2 }}
        />
      </AreaChart>
    </ResponsiveContainer>
  );
}
