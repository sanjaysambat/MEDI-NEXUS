"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import {
  Award,
  Search,
  CheckCircle2,
  AlertTriangle,
  Clock,
  Info,
  ShieldCheck,
  Inbox,
  ArrowRight,
} from "lucide-react";
import {
  hrService,
  type StaffMember,
} from "@/services/hr.service";

export default function HrCredentialsPage() {
  const [staff, setStaff] = useState<StaffMember[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");

  const credentialNotice = hrService.getCredentialNotice();
  const clinicalDisclaimer = hrService.getClinicalSafetyDisclaimer();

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

  const filtered = staff.filter((s) => {
    if (!search) return true;
    return (
      s.fullName.toLowerCase().includes(search.toLowerCase()) ||
      (s.registrationNumber && s.registrationNumber.toLowerCase().includes(search.toLowerCase())) ||
      (s.qualification && s.qualification.toLowerCase().includes(search.toLowerCase()))
    );
  });

  return (
    <div className="space-y-6">
      {/* ── Page Header ── */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 border-b border-slate-800 pb-4">
        <div>
          <div className="flex items-center gap-2">
            <Award className="h-6 w-6 text-amber-400" />
            <h1 className="text-xl sm:text-2xl font-black text-white tracking-tight">
              Clinical Credential Management & Primary Source Tracking
            </h1>
          </div>
          <p className="text-sm text-slate-400 mt-1">
            Verification status of medical degrees, specialty fellowships, and state medical council registrations.
          </p>
        </div>
      </div>

      {/* ── Disclaimers ── */}
      <div className="space-y-2">
        <div className="p-3.5 rounded-xl bg-slate-950 border border-slate-800 flex items-center gap-3 text-xs text-slate-400">
          <Info className="h-5 w-5 shrink-0 text-amber-400" />
          <span>{credentialNotice}</span>
        </div>
        <div className="p-3 rounded-xl bg-amber-950/30 border border-amber-900/50 flex items-center gap-2 text-xs text-amber-300">
          <AlertTriangle className="h-4 w-4 shrink-0 text-amber-400" />
          <span>{clinicalDisclaimer}</span>
        </div>
      </div>

      {/* ── Search Station ── */}
      <div className="bg-slate-800/80 rounded-2xl p-4 sm:p-5 border border-slate-700/60 shadow-lg">
        <div className="relative max-w-md">
          <Search className="absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search credential by clinician or registration number..."
            className="w-full bg-slate-900 border border-slate-700 rounded-xl pl-10 pr-3 py-2.5 text-xs text-white placeholder-slate-500 focus:ring-2 focus:ring-amber-500 min-h-[44px]"
          />
        </div>
      </div>

      {/* ── Credentials List ── */}
      {loading ? (
        <div className="p-12 text-center text-slate-400">
          <div className="animate-spin h-8 w-8 border-2 border-amber-500 border-t-transparent rounded-full mx-auto mb-3" />
          <p className="text-xs">Querying medical credential ledgers...</p>
        </div>
      ) : filtered.length === 0 ? (
        /* Empty State */
        <div className="bg-slate-800/40 rounded-2xl p-12 border border-dashed border-slate-800 text-center">
          <Inbox className="h-12 w-12 text-slate-600 mx-auto mb-3" />
          <h3 className="text-base font-bold text-slate-300">No credentials registered for verification</h3>
          <p className="text-xs text-slate-500 max-w-md mx-auto mt-1">
            No credential records match your search criteria.
          </p>
        </div>
      ) : (
        <div className="space-y-3">
          {filtered.map((item) => (
            <div
              key={item.id}
              className="bg-slate-800/70 border border-slate-700/60 rounded-2xl p-4 sm:p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4 hover:border-slate-600 transition-all"
            >
              <div className="space-y-1.5 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-bold text-sm text-white">{item.fullName}</span>
                  <span className="text-[10px] font-bold bg-indigo-950 text-indigo-300 border border-indigo-800 px-2 py-0.5 rounded">
                    {item.role}
                  </span>
                  <span
                    className={`text-[10px] font-bold px-2 py-0.5 rounded border ${
                      item.credentialStatus === "VALID"
                        ? "bg-emerald-950/60 text-emerald-400 border-emerald-800/60"
                        : "bg-amber-950/60 text-amber-400 border-amber-800/60"
                    }`}
                  >
                    {item.credentialStatus === "VALID" ? "VERIFIED COUNCIL REGISTRATION" : "PENDING AUDIT"}
                  </span>
                </div>

                <div className="flex flex-wrap items-center gap-4 text-xs text-slate-400">
                  <span>
                    Qualification: <strong className="text-indigo-300 font-mono">{item.qualification}</strong>
                  </span>
                  <span>•</span>
                  <span>
                    Council Registration:{" "}
                    <strong className="text-slate-200 font-mono">
                      {item.registrationNumber || "Pending Issuance"}
                    </strong>
                  </span>
                  <span>•</span>
                  <span>Facility: {item.hospitalName}</span>
                </div>
              </div>

              <div className="shrink-0">
                <Link
                  href={`/hr/staff/${item.id}`}
                  className="inline-flex items-center gap-1.5 bg-slate-950 hover:bg-slate-900 text-slate-300 text-xs font-semibold px-3 py-2 rounded-xl transition-colors border border-slate-800 min-h-[38px]"
                >
                  <span>Inspect Credentials</span>
                  <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
