"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import {
  FileBadge,
  Search,
  CheckCircle2,
  AlertTriangle,
  Info,
  ShieldCheck,
  Inbox,
  ArrowRight,
} from "lucide-react";
import {
  hrService,
  type StaffMember,
} from "@/services/hr.service";

export default function HrLicensesPage() {
  const [staff, setStaff] = useState<StaffMember[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");

  const licenseNotice = hrService.getLicenseNotice();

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
      (s.registrationNumber && s.registrationNumber.toLowerCase().includes(search.toLowerCase()))
    );
  });

  return (
    <div className="space-y-6">
      {/* ── Page Header ── */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 border-b border-slate-800 pb-4">
        <div>
          <div className="flex items-center gap-2">
            <FileBadge className="h-6 w-6 text-sky-400" />
            <h1 className="text-xl sm:text-2xl font-black text-white tracking-tight">
              Medical Practitioner Licensure & Council Registration
            </h1>
          </div>
          <p className="text-sm text-slate-400 mt-1">
            Tracking of State Medical Council licenses, National Medical Commission records, and practice authorization.
          </p>
        </div>
      </div>

      {/* ── Boundary Notice ── */}
      <div className="p-3.5 rounded-xl bg-slate-950 border border-slate-800 flex items-center gap-3 text-xs text-slate-400">
        <Info className="h-5 w-5 shrink-0 text-sky-400" />
        <span>{licenseNotice}</span>
      </div>

      {/* ── Search Bar ── */}
      <div className="bg-slate-800/80 rounded-2xl p-4 sm:p-5 border border-slate-700/60 shadow-lg">
        <div className="relative max-w-md">
          <Search className="absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search licenses by practitioner or registration number..."
            className="w-full bg-slate-900 border border-slate-700 rounded-xl pl-10 pr-3 py-2.5 text-xs text-white placeholder-slate-500 focus:ring-2 focus:ring-sky-500 min-h-[44px]"
          />
        </div>
      </div>

      {/* ── License Cards ── */}
      {loading ? (
        <div className="p-12 text-center text-slate-400">
          <div className="animate-spin h-8 w-8 border-2 border-sky-500 border-t-transparent rounded-full mx-auto mb-3" />
          <p className="text-xs">Querying professional license directory...</p>
        </div>
      ) : filtered.length === 0 ? (
        /* Empty State */
        <div className="bg-slate-800/40 rounded-2xl p-12 border border-dashed border-slate-800 text-center">
          <Inbox className="h-12 w-12 text-slate-600 mx-auto mb-3" />
          <h3 className="text-base font-bold text-slate-300">No medical licenses on file</h3>
          <p className="text-xs text-slate-500 max-w-md mx-auto mt-1">
            No professional medical licenses match your search parameters.
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {filtered.map((item) => (
            <div
              key={item.id}
              className="bg-slate-800/70 border border-slate-700/60 rounded-2xl p-5 hover:border-slate-600 transition-all flex flex-col justify-between space-y-4"
            >
              <div>
                <div className="flex items-start justify-between gap-2 mb-2">
                  <div>
                    <h3 className="font-bold text-white text-sm">{item.fullName}</h3>
                    <span className="text-xs text-slate-400">{item.specialty}</span>
                  </div>
                  <span
                    className={`text-[10px] font-bold border px-2 py-0.5 rounded ${
                      item.verificationStatus === "VERIFIED"
                        ? "bg-emerald-950 text-emerald-400 border-emerald-800"
                        : "bg-amber-950 text-amber-400 border-amber-800"
                    }`}
                  >
                    {item.verificationStatus}
                  </span>
                </div>

                <div className="space-y-1.5 mt-3 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="text-slate-400">License Number:</span>
                    <span className="font-mono text-slate-200 font-bold">
                      {item.licenseNumber || item.registrationNumber || "Not recorded"}
                    </span>
                  </div>
                  <div className="flex items-center justify-between">
                    <span className="text-slate-400">License Expiry:</span>
                    <span className="text-slate-200 font-mono">
                      {item.licenseExpiry || "Not recorded"}
                    </span>
                  </div>
                  <div className="flex items-center justify-between">
                    <span className="text-slate-400">Hospital / Dept:</span>
                    <span className="text-slate-200 font-medium">{item.hospitalName || item.department || "Unassigned"}</span>
                  </div>
                </div>
              </div>

              <div className="pt-3 border-t border-slate-700/40 flex items-center justify-between">
                <span className="text-[11px] text-slate-400">Credential State: {item.credentialStatus}</span>
                <Link
                  href={`/hr/staff/${item.id}`}
                  className="inline-flex items-center gap-1.5 bg-slate-900 hover:bg-slate-800 text-slate-300 text-xs font-semibold px-3 py-1.5 rounded-xl transition-colors border border-slate-700 min-h-[38px]"
                >
                  <span>License Details</span>
                  <ArrowRight className="h-3 w-3" />
                </Link>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
