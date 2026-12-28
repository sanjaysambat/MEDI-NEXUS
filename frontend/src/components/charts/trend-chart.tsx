"use client";
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { Point } from "@/types";

export function TrendChart({ title, data, unit }: { title: string; data: Point[]; unit?: string }) {
  const hasSecond = data.some((d) => d.value2 !== undefined);
  return (
    <section className="surface p-5" aria-label={title}>
      <h3 className="mb-4 text-base font-semibold text-[#17132B]">{title}</h3>
      <div className="h-64 w-full">
        <ResponsiveContainer>
          <AreaChart data={data} margin={{ left: -16, right: 8, top: 4 }}>
            <defs>
              <linearGradient id="mnxVioletFillA" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="#7000D8" stopOpacity={0.32} />
                <stop offset="100%" stopColor="#C8A2FF" stopOpacity={0.02} />
              </linearGradient>
            </defs>
            <CartesianGrid stroke="#EDE2FF" vertical={false} />
            <XAxis dataKey="name" tickLine={false} axisLine={false} fontSize={12} stroke="#6E5E8F" />
            <YAxis tickLine={false} axisLine={false} fontSize={12} stroke="#6E5E8F" />
            <Tooltip
              contentStyle={{
                backgroundColor: "rgba(255, 255, 255, 0.96)",
                borderRadius: "12px",
                border: "1px solid #DEC8FF",
                boxShadow: "0 8px 24px rgba(112, 0, 216, 0.12)",
              }}
              formatter={(v: number) => (unit ? `${v} ${unit}` : v)}
            />
            <Area
              type="monotone"
              dataKey="value"
              stroke="#7000D8"
              strokeWidth={2.5}
              fill="url(#mnxVioletFillA)"
            />
            {hasSecond && (
              <Area
                type="monotone"
                dataKey="value2"
                stroke="#C026D3"
                strokeWidth={2}
                fill="none"
              />
            )}
          </AreaChart>
        </ResponsiveContainer>
      </div>
    </section>
  );
}
