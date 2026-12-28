import type { Doctor, DoctorDetail } from "@/types";
import Link from "next/link";
import { StatusBadge } from "@/components/ui/badge";

export function DoctorCard({ d }: { d: Doctor | DoctorDetail }) {
  const isAvailable = d.available;
  const isVerified = "verification" in d ? d.verification === "VERIFIED" : false;
  
  return (
    <article className="card p-5 hover:shadow-md transition-shadow flex flex-col h-full">
      <div className="flex items-start justify-between mb-3">
        <div>
          <div className="flex items-center gap-2">
            <h3 className="font-semibold text-lg text-navy-900">{d.name}</h3>
            {isVerified && <StatusBadge status="Verified" tone="ok" className="px-1.5 py-0.5 text-[10px]" />}
          </div>
          <p className="text-sm text-medical-600 font-medium">{d.specialty}</p>
          <p className="text-sm text-slate-500 mt-1">{d.experienceYears} yrs exp · {d.hospital}</p>
        </div>
      </div>
      
      {"consultationModes" in d && (
        <p className="text-xs text-slate-500 mb-2">Modes: {(d as DoctorDetail).consultationModes.replace("_", " ")}</p>
      )}

      {"consultationFee" in d && (
        <p className="text-sm font-medium text-navy-900 mb-3">Fee: ${(d as DoctorDetail).consultationFee}</p>
      )}

      <div className="mt-auto pt-4 border-t border-mist space-y-3">
        <div className="flex items-center justify-between text-sm">
          <span className={`rounded-full px-2.5 py-1 text-xs font-medium ${isAvailable ? "bg-teal-50 text-teal-700" : "bg-slate-100 text-slate-500"}`}>
            {isAvailable ? "Available Today" : "Unavailable"}
          </span>
          {"nextSlot" in d && d.nextSlot && <span className="text-slate-600 font-medium">Next: {d.nextSlot}</span>}
        </div>
        
        <div className="flex gap-2">
          <Link href={`/find-doctor/${d.id}`} className="flex-1">
            <button className="w-full px-4 py-2 text-sm font-medium text-sky-700 bg-sky-50 hover:bg-sky-100 border border-sky-100/80 rounded-lg transition-colors">
              View Profile
            </button>
          </Link>
          <Link href={`/find-doctor/${d.id}/book`} className="flex-1">
            <button className="btn-primary w-full text-sm">Book</button>
          </Link>
        </div>
      </div>
    </article>
  );
}
