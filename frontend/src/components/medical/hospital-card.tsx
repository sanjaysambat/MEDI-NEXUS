import { Ambulance, MapPin, ShieldCheck } from "lucide-react";
import { StatusBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import type { Hospital, HospitalDetail } from "@/types";
import Link from "next/link";

export function HospitalCard({ h }: { h: Hospital | HospitalDetail }) {
  const isVerified = "verification" in h ? h.verification === "VERIFIED" : false;
  const city = "city" in h ? h.city : undefined;

  return (
    <article className="surface flex flex-col gap-3 p-5 transition-shadow duration-base hover:shadow-lift h-full border border-mist bg-white rounded-card">
      <div className="flex items-start justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <h3 className="text-base font-semibold text-navy-900">{h.name}</h3>
            {isVerified && <ShieldCheck className="w-4 h-4 text-green-500" />}
          </div>
          <p className="mt-0.5 flex items-center gap-1 text-sm text-slate-500">
            <MapPin aria-hidden className="h-4 w-4" />
            {h.distanceKm ? `${h.distanceKm} km away` : city ? city : 'Location info'} · {h.type.toLowerCase()}
          </p>
        </div>
        {h.emergency && <StatusBadge status="24/7 emergency" tone="danger" />}
      </div>
      
      {h.departments && h.departments.length > 0 && (
        <p className="text-sm text-slate-600 line-clamp-1"><span className="font-semibold text-navy-900">Departments:</span> {h.departments.join(", ")}</p>
      )}
      {h.facilities && h.facilities.length > 0 && (
        <p className="text-sm text-slate-600 line-clamp-1"><span className="font-semibold text-navy-900">Facilities:</span> {h.facilities.join(", ")}</p>
      )}
      
      <div className="mt-auto grid grid-cols-2 gap-2 pt-4">
        <Link href={`/hospitals/${h.id}`} className="w-full">
          <Button variant="secondary" size="sm" className="w-full">View details</Button>
        </Link>
        <Button size="sm" className="w-full">Get directions</Button>
      </div>
    </article>
  );
}
