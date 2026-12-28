"use client";

import { useEffect, useState, useMemo, useCallback } from "react";
import Link from "next/link";
import {
  Users,
  Search,
  Filter,
  Clock,
  CheckCircle2,
  AlertTriangle,
  RefreshCw,
  Film,
  Eye,
  ShieldCheck,
  Inbox,
  FileText,
  Calendar,
  Lock,
} from "lucide-react";
import { radiologyService, type ImagingStudy } from "@/services/radiology.service";

interface PatientStudyGroup {
  patientId: string;
  studies: ImagingStudy[];
}

export default function RadiologyPatientsPage() {
  const [studies, setStudies] = useState<ImagingStudy[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [selectedPatientId, setSelectedPatientId] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const records = await radiologyService.listStudies({ limit: 100 });
      setStudies(records);
    } catch {
      setStudies([]);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const patientGroups = useMemo(() => {
    const map = new Map<string, ImagingStudy[]>();
    for (const s of studies) {
      const pid = s.patientId || "Unlinked Vault Records";
      if (!map.has(pid)) {
        map.set(pid, []);
      }
      map.get(pid)!.push(s);
    }

    const groups: PatientStudyGroup[] = [];
    map.forEach((studs, patientId) => {
      groups.push({ patientId, studies: studs });
    });
    return groups;
  }, [studies]);

  const filteredGroups = useMemo(() => {
    return patientGroups.filter((g) => {
      const q = search.toLowerCase().trim();
      return (
        !q ||
        g.patientId.toLowerCase().includes(q) ||
        g.studies.some(
          (s) =>
            s.fileName.toLowerCase().includes(q) ||
            s.modality.toLowerCase().includes(q) ||
            (s.bodySite && s.bodySite.toLowerCase().includes(q))
        )
      );
    });
  }, [patientGroups, search]);

  return (
    <div className="space-y-6">
      {/* ── Page Header ── */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">
            Patient Imaging History
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Longitudinal multi-study record review with strict patient privacy boundaries and IDOR containment.
          </p>
        </div>

        <button
          onClick={loadData}
          className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2 text-sm font-semibold text-slate-700 shadow-sm hover:bg-slate-50 transition-colors"
        >
          <RefreshCw className="h-4 w-4" />
          Refresh History
        </button>
      </div>

      {/* ── Search Bar ── */}
      <div className="relative w-full max-w-md">
        <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400" />
        <input
          aria-label="Search patient imaging history by reference ID or study"
          type="text"
          placeholder="Search by Patient Reference ID or study..."
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          className="w-full rounded-xl border border-slate-200 bg-white pl-9 pr-3 py-2 text-xs text-slate-900 placeholder-slate-400 focus:border-cyan-500 focus:outline-none"
        />
      </div>

      {/* ── Longitudinal Patient Groups ── */}
      {loading ? (
        <div className="rounded-2xl border border-slate-200 bg-white p-12 text-center">
          <div className="inline-block h-6 w-6 animate-spin rounded-full border-2 border-cyan-600 border-t-transparent" />
          <p className="mt-2 text-xs text-slate-500">Retrieving patient longitudinal imaging records...</p>
        </div>
      ) : filteredGroups.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-slate-200 bg-white p-12 text-center">
          <Inbox className="mx-auto h-8 w-8 text-slate-400" />
          <h3 className="mt-2 text-sm font-semibold text-slate-900">
            No imaging history available.
          </h3>
          <p className="mt-1 text-xs text-slate-500">
            No patient longitudinal imaging records match your active search query.
          </p>
        </div>
      ) : (
        <div className="space-y-4">
          {filteredGroups.map((group) => (
            <div
              key={group.patientId}
              className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm space-y-4"
            >
              <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between border-b border-slate-100 pb-3">
                <div className="flex items-center gap-3">
                  <div className="rounded-xl bg-cyan-100 p-2 text-cyan-800">
                    <Users className="h-5 w-5" />
                  </div>
                  <div>
                    <h3 className="text-sm font-bold text-slate-900">
                      Patient Ref: {group.patientId}
                    </h3>
                    <p className="text-xs text-slate-500">
                      {group.studies.length} longitudinal imaging {group.studies.length === 1 ? "study" : "studies"} recorded
                    </p>
                  </div>
                </div>

                <span className="rounded-full bg-slate-100 px-3 py-1 text-xs font-semibold text-slate-700 self-start sm:self-center">
                  Protected Clinical Record
                </span>
              </div>

              {/* Patient's Studies Grid */}
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
                {group.studies.map((study) => (
                  <div
                    key={study.id}
                    className="rounded-xl border border-slate-100 bg-slate-50/70 p-4 space-y-2"
                  >
                    <div className="flex items-center justify-between">
                      <span className="rounded bg-slate-900 px-2 py-0.5 text-[10px] font-bold text-white">
                        {study.modality}
                      </span>
                      <span
                        className={`text-[10px] font-bold uppercase ${
                          study.status === "CLINICIAN_REVIEWED"
                            ? "text-emerald-700"
                            : "text-amber-700"
                        }`}
                      >
                        {study.status}
                      </span>
                    </div>

                    <h4 className="text-xs font-bold text-slate-900 truncate">
                      {study.fileName}
                    </h4>

                    <p className="text-xs text-slate-600">
                      Target: <span className="font-medium">{study.bodySite || "Standard Region"}</span>
                    </p>

                    <div className="flex items-center justify-between pt-2 border-t border-slate-200/60 text-[11px] text-slate-500">
                      <span>{study.createdAt ? study.createdAt.split("T")[0] : "Logged"}</span>
                      <Link
                        href={`/radiology/viewer?studyId=${study.id}`}
                        className="font-semibold text-cyan-600 hover:text-cyan-800 inline-flex items-center gap-1"
                      >
                        <Eye className="h-3 w-3" />
                        Inspect
                      </Link>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          ))}
        </div>
      )}

      {/* ── Patient Imaging Privacy Policy Notice ── */}
      <div className="rounded-2xl border border-slate-200 bg-slate-50/70 p-5">
        <div className="flex items-start gap-3">
          <ShieldCheck className="h-5 w-5 text-slate-700 mt-0.5 shrink-0" />
          <div className="space-y-1 text-xs text-slate-600">
            <h4 className="font-semibold text-slate-900">
              Patient Imaging Privacy & IDOR Containment Policy
            </h4>
            <p>
              Patient imaging history is strictly access-controlled. Access to prior imaging studies is permitted exclusively for clinical continuity of care and requires active patient consent or clinician authorization. Unauthorized access attempts across tenant boundaries are logged to the regulatory audit stream.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
