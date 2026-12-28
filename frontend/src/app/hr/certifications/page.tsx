"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import {
  Shield,
  FileBadge,
  Search,
  CheckCircle2,
  Info,
  Inbox,
  ArrowRight,
} from "lucide-react";
import {
  hrService,
  type StaffMember,
} from "@/services/hr.service";

export default function HrCertificationsPage() {
  const [staff, setStaff] = useState<StaffMember[]>([]);
  const [loading, setLoading] = useState(true);

  const certNotice = hrService.getCertificationNotice();

  useEffect(() => {
    async function loadData() {
      setLoading(true);
      try {
        const data = await hrService.listStaff();
        setStaff(data);
      } catch {
        setStaff([]);
      } finally {
        setLoading(false);
      }
    }
    loadData();
  }, []);

  return (
    <div className="space-y-6">
      {/* ── Page Header ── */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 border-b border-slate-800 pb-4">
        <div>
          <div className="flex items-center gap-2">
            <Shield className="h-6 w-6 text-purple-400" />
            <h1 className="text-xl sm:text-2xl font-black text-white tracking-tight">
              Clinical Board Certifications & Continuing Medical Education (CME)
            </h1>
          </div>
          <p className="text-sm text-slate-400 mt-1">
            Tracking of specialized medical board fellowships, life-support credentials (BLS/ACLS), and clinical skill accreditations.
          </p>
        </div>
      </div>

      {/* ── Boundary Notice ── */}
      <div className="p-3.5 rounded-xl bg-slate-950 border border-slate-800 flex items-center gap-3 text-xs text-slate-400">
        <Info className="h-5 w-5 shrink-0 text-purple-400" />
        <span>{certNotice}</span>
      </div>

      {/* ── Certification Directory ── */}
      {loading ? (
        <div className="p-12 text-center text-slate-400">
          <div className="animate-spin h-8 w-8 border-2 border-purple-500 border-t-transparent rounded-full mx-auto mb-3" />
          <p className="text-xs">Querying clinical certification records...</p>
        </div>
      ) : staff.length === 0 ? (
        /* Empty State */
        <div className="bg-slate-800/40 rounded-2xl p-12 border border-dashed border-slate-800 text-center">
          <Inbox className="h-12 w-12 text-slate-600 mx-auto mb-3" />
          <h3 className="text-base font-bold text-slate-300">No specialty certifications recorded</h3>
          <p className="text-xs text-slate-500 max-w-md mx-auto mt-1">
            No active certification records found on file.
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {staff.map((s) => (
            <div
              key={s.id}
              className="bg-slate-800/70 border border-slate-700/60 rounded-2xl p-5 hover:border-slate-600 transition-all space-y-4"
            >
              <div className="flex items-start justify-between">
                <div>
                  <h3 className="font-bold text-white text-sm">{s.fullName}</h3>
                  <span className="text-xs text-purple-400 font-medium">{s.specialty}</span>
                </div>
                <span className="text-[10px] font-bold bg-purple-950 text-purple-300 border border-purple-800 px-2 py-0.5 rounded">
                  SPECIALIST
                </span>
              </div>

              <div className="space-y-2 text-xs">
                <div className="p-3 bg-slate-900/60 border border-slate-800 rounded-xl space-y-1">
                  <div className="flex items-center justify-between font-bold text-slate-300">
                    <span>Board Certification &amp; CME Records</span>
                    <span className="text-amber-400 text-[10px]">NOT CONNECTED</span>
                  </div>
                  <p className="text-[11px] text-slate-500">
                    No persisted board certification or CME repository exists in API v2 for {s.fullName}.
                  </p>
                </div>
              </div>

              <div className="pt-2 border-t border-slate-700/40 flex items-center justify-between">
                <span className="text-[11px] text-slate-400">Hospital: {s.hospitalName}</span>
                <Link
                  href={`/hr/staff/${s.id}`}
                  className="text-xs font-bold text-indigo-400 hover:text-indigo-300 transition-colors"
                >
                  View Details →
                </Link>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
