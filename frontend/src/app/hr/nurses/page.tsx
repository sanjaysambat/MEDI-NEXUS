"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import {
  HeartPulse,
  Info,
  Building2,
  Inbox,
} from "lucide-react";
import { inpatientService, type WardData } from "@/services/inpatient.service";
import { hospitalService } from "@/services/hospital.service";

export default function HrNursesPage() {
  const [wards, setWards] = useState<WardData[]>([]);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    async function loadWards() {
      try {
        const hospitals = await hospitalService.list({ limit: 10 });
        const hospitalList = Array.isArray(hospitals) ? hospitals : [];
        const wardLists = await Promise.all(
          hospitalList.map((h) => inpatientService.listWards({ hospitalId: h.id }))
        );
        if (active) {
          setWards(wardLists.flat());
        }
      } catch {
        if (active) {
          setErrorMsg("Unable to fetch inpatient ward configurations from backend.");
        }
      } finally {
        if (active) {
          setLoading(false);
        }
      }
    }
    loadWards();
    return () => {
      active = false;
    };
  }, []);

  return (
    <div className="space-y-6">
      {/* Page Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 border-b border-slate-800 pb-4">
        <div>
          <div className="flex items-center gap-2">
            <HeartPulse className="h-6 w-6 text-rose-400" />
            <h1 className="text-xl sm:text-2xl font-black text-white tracking-tight">
              Nursing & Clinical Support Staff Directory
            </h1>
          </div>
          <p className="text-sm text-slate-400 mt-1">
            Configured inpatient wards and nursing workspace boundary status.
          </p>
        </div>
      </div>

      {/* Canonical Role Architecture Disclosure */}
      <div className="p-4 rounded-xl bg-slate-950 border border-slate-800 space-y-2 text-xs text-slate-400">
        <div className="flex items-center gap-2 text-indigo-400 font-bold">
          <Info className="h-4 w-4 shrink-0" />
          <span>Role Model & Nursing Roster Backend Boundary</span>
        </div>
        <p className="text-slate-300 leading-relaxed">
          Platform role architecture defines the canonical clinical and administrative roles (including <span className="font-mono text-white">NURSE</span> alongside <span className="font-mono text-white">PATIENT, DOCTOR, HOSPITAL_ADMIN, LAB_ADMIN, PHARMACY_ADMIN, INSURANCE_AGENT, PARAMEDIC, RADIOLOGIST, HR_ADMIN, QUALITY_ADMIN, EMPLOYEE, SYSTEM_ADMIN</span>). While staff employment records are managed in <span className="font-mono text-white">/hr/staff</span> (<span className="font-mono text-white">/api/v1/hr/staff</span>), a dedicated nursing shift-roster scheduling table is staged for a future governed migration; no individual shift assignments are fabricated here.
        </p>
      </div>

      {errorMsg && (
        <div className="p-4 rounded-xl bg-amber-950/50 border border-amber-800/60 text-xs text-amber-200">
          {errorMsg}
        </div>
      )}

      {loading ? (
        <div className="p-8 rounded-2xl bg-slate-800/40 border border-slate-700/50 text-center text-sm text-slate-400">
          Loading hospital ward configuration...
        </div>
      ) : wards.length === 0 ? (
        <div className="p-8 rounded-2xl bg-slate-800/50 border border-slate-700/60 text-center space-y-3">
          <div className="mx-auto h-10 w-10 rounded-xl bg-slate-900 border border-slate-700 flex items-center justify-center text-slate-400">
            <Inbox className="h-5 w-5" />
          </div>
          <h2 className="text-sm font-bold text-white">No Persisted Nursing Roster Available</h2>
          <p className="text-xs text-slate-400 max-w-xl mx-auto">
            Individual nurse shift assignments are not stored in the current database schema, and no inpatient wards were returned for this account.
          </p>
          <Link
            href="/nurse/dashboard"
            className="inline-block text-xs font-bold text-indigo-400 hover:text-indigo-300 transition-colors"
          >
            Open Nursing Workspace →
          </Link>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {wards.map((ward) => (
            <div
              key={ward.id}
              className="bg-slate-800/70 border border-slate-700/60 rounded-2xl p-5 hover:border-slate-600 transition-all flex flex-col justify-between space-y-4"
            >
              <div>
                <div className="flex items-start justify-between gap-2 mb-2">
                  <div className="flex items-center gap-2.5">
                    <div className="h-9 w-9 rounded-xl bg-slate-900 flex items-center justify-center text-rose-400 border border-slate-700">
                      <Building2 className="h-5 w-5" />
                    </div>
                    <div>
                      <h3 className="font-bold text-white text-sm">{ward.name}</h3>
                      <span className="text-xs text-slate-400">{ward.wardType}</span>
                    </div>
                  </div>
                  <span className="text-[10px] font-bold bg-slate-900 text-slate-300 border border-slate-700 px-2 py-0.5 rounded">
                    ROSTER NOT CONNECTED
                  </span>
                </div>

                <div className="space-y-1.5 mt-3 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="text-slate-400">Bed Capacity / Occupied:</span>
                    <span className="text-slate-200 font-semibold font-mono">
                      {ward.occupiedBeds} / {ward.capacity} beds
                    </span>
                  </div>
                  <div className="flex items-center justify-between">
                    <span className="text-slate-400">Nursing Shift Assignment:</span>
                    <span className="text-amber-300 font-medium">Data Unavailable (Schema Pending)</span>
                  </div>
                </div>
              </div>

              <div className="pt-3 border-t border-slate-700/40 flex items-center justify-between">
                <span className="text-[11px] text-slate-500 font-mono">
                  {ward.floorLocation || "Hospital Inpatient Unit"}
                </span>
                <Link
                  href="/nurse/dashboard"
                  className="text-xs font-bold text-indigo-400 hover:text-indigo-300 transition-colors"
                >
                  Open Nursing Workspace →
                </Link>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
