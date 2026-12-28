import { Star, Video, Building2 } from "lucide-react";
import { StatusBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import type { Doctor } from "@/types";

export function DoctorCard({ d }: { d: Doctor }) {
  const initials = d.name.replace("Dr. ", "").split(" ").map((p) => p[0]).slice(0, 2).join("");
  return (
    <article className="surface flex flex-col gap-4 p-5 transition-shadow duration-base hover:shadow-lift">
      <div className="flex items-start gap-3">
        <span aria-hidden className="grid h-14 w-14 shrink-0 place-items-center rounded-full bg-brand-50 font-display font-bold text-brand-700">{initials}</span>
        <div className="min-w-0">
          <h3 className="truncate text-base font-semibold">{d.name}</h3>
          <p className="text-sm text-mist-600">{d.specialty} · {d.experienceYears} yrs experience</p>
          <p className="mt-1 flex items-center gap-1 text-sm text-mist-600"><Building2 aria-hidden className="h-4 w-4" />{d.hospital}</p>
        </div>
      </div>
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <span className="inline-flex items-center gap-1 font-semibold"><Star aria-hidden className="h-4 w-4 fill-amber-400 text-amber-400" />{d.rating.toFixed(1)}</span>
        <StatusBadge tone={d.available ? "ok" : "neutral"}>{d.available ? "Available" : "Fully booked today"}</StatusBadge>
        <span className="inline-flex items-center gap-1 text-mist-600"><Video aria-hidden className="h-4 w-4" />{d.mode}</span>
      </div>
      <p className="text-sm text-mist-600">Next slot: <span className="font-semibold text-navy-900">{d.nextSlot}</span></p>
      <Button className="mt-auto w-full">Book appointment</Button>
    </article>
  );
}
