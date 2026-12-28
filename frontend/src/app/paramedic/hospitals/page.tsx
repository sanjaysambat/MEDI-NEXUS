"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import {
  Building2,
  Search,
  Phone,
  MapPin,
  CheckCircle,
  AlertCircle,
  Filter,
  ArrowRight,
  ShieldCheck,
  Info,
} from "lucide-react";
import {
  paramedicService,
} from "@/services/paramedic.service";
import {
  type EmergencyHospital,
} from "@/services/emergency.service";

export default function ParamedicHospitalsPage() {
  const [hospitals, setHospitals] = useState<EmergencyHospital[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [selectedCity, setSelectedCity] = useState("");
  const [selectedDepartment, setSelectedDepartment] = useState("");

  const capacityNotice = paramedicService.getHospitalCapacityNotice();

  const loadHospitals = async () => {
    setLoading(true);
    try {
      const data = await paramedicService.getDestinationHospitals({
        city: selectedCity || undefined,
        search: search || undefined,
      });
      setHospitals(data);
    } catch {
      setHospitals([]);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadHospitals();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedCity]);

  const handleSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    loadHospitals();
  };

  // Client-side filtering by department if requested
  const filteredHospitals = hospitals.filter((h) => {
    if (!selectedDepartment) return true;
    const deps = h.departments || [];
    return deps.some((d) => d.toLowerCase().includes(selectedDepartment.toLowerCase()));
  });

  return (
    <div className="space-y-6">
      {/* ── Page Header ── */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 border-b border-slate-800 pb-4">
        <div>
          <div className="flex items-center gap-2">
            <Building2 className="h-6 w-6 text-rose-500" />
            <h1 className="text-xl sm:text-2xl font-black text-white tracking-tight">
              Emergency Receiving Hospitals Directory
            </h1>
          </div>
          <p className="text-sm text-slate-400 mt-1">
            Verified emergency departments, accredited trauma centers, and destination handover coordination.
          </p>
        </div>
      </div>

      {/* ── Truthful Capacity Notice ── */}
      <div className="p-3.5 rounded-xl bg-slate-950 border border-slate-800 flex items-center gap-3 text-xs text-slate-400">
        <Info className="h-5 w-5 shrink-0 text-sky-400" />
        <span>{capacityNotice}</span>
      </div>

      {/* ── Search and Filter Station ── */}
      <div className="bg-slate-800/80 rounded-2xl p-4 sm:p-5 border border-slate-700/60 shadow-lg space-y-3">
        <form onSubmit={handleSearchSubmit} className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          <div className="relative sm:col-span-1">
            <Search className="absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search facility name..."
              className="w-full bg-slate-900 border border-slate-700 rounded-xl pl-10 pr-3 py-2.5 text-xs text-white placeholder-slate-500 focus:ring-2 focus:ring-rose-500 min-h-[44px]"
            />
          </div>

          <div>
            <select
              value={selectedCity}
              onChange={(e) => setSelectedCity(e.target.value)}
              className="w-full bg-slate-900 border border-slate-700 rounded-xl px-3 py-2.5 text-xs text-white focus:ring-2 focus:ring-rose-500 min-h-[44px]"
            >
              <option value="">All Regions / Cities</option>
              <option value="Bengaluru">Bengaluru</option>
              <option value="Mumbai">Mumbai</option>
              <option value="Delhi">Delhi NCR</option>
              <option value="Hyderabad">Hyderabad</option>
              <option value="Chennai">Chennai</option>
            </select>
          </div>

          <div>
            <select
              value={selectedDepartment}
              onChange={(e) => setSelectedDepartment(e.target.value)}
              className="w-full bg-slate-900 border border-slate-700 rounded-xl px-3 py-2.5 text-xs text-white focus:ring-2 focus:ring-rose-500 min-h-[44px]"
            >
              <option value="">All Specializations</option>
              <option value="Emergency">Emergency / Trauma</option>
              <option value="Cardiology">Cardiology / STEMI</option>
              <option value="Neurology">Neurology / Stroke</option>
              <option value="Pediatrics">Pediatrics</option>
              <option value="ICU">Critical Care / ICU</option>
            </select>
          </div>
        </form>
      </div>

      {/* ── Hospital List ── */}
      {loading ? (
        <div className="p-12 text-center text-slate-400">
          <div className="animate-spin h-8 w-8 border-2 border-rose-500 border-t-transparent rounded-full mx-auto mb-3" />
          <p className="text-xs">Querying accredited emergency facilities...</p>
        </div>
      ) : filteredHospitals.length === 0 ? (
        /* Empty State */
        <div className="bg-slate-800/40 rounded-2xl p-12 border border-dashed border-slate-800 text-center">
          <Building2 className="h-12 w-12 text-slate-600 mx-auto mb-3" />
          <h3 className="text-base font-bold text-slate-300">No emergency facilities found</h3>
          <p className="text-xs text-slate-500 max-w-md mx-auto mt-1">
            No accredited emergency receiving hospitals match your search criteria. Try broadening your location filter or search keywords.
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {filteredHospitals.map((hospital) => (
            <div
              key={hospital.id}
              className="bg-slate-800/70 border border-slate-700/60 rounded-2xl p-5 hover:border-slate-600 transition-all flex flex-col justify-between space-y-4"
            >
              <div>
                <div className="flex items-start justify-between gap-3 mb-2">
                  <div className="flex items-center gap-2">
                    <div className="h-9 w-9 rounded-xl bg-slate-900 flex items-center justify-center text-rose-400 border border-slate-700">
                      <Building2 className="h-5 w-5" />
                    </div>
                    <div>
                      <h3 className="font-bold text-white text-sm">{hospital.name}</h3>
                      <div className="flex items-center gap-1.5 text-xs text-slate-400">
                        <MapPin className="h-3.5 w-3.5 text-slate-500" />
                        <span>
                          {hospital.city ? `${hospital.city}, ${hospital.state || "India"}` : "Accredited Emergency Center"}
                        </span>
                      </div>
                    </div>
                  </div>

                  <span className="inline-flex items-center gap-1 text-[10px] font-bold text-emerald-400 bg-emerald-950/60 border border-emerald-800/60 px-2 py-0.5 rounded">
                    <ShieldCheck className="h-3 w-3" />
                    ACCREDITED
                  </span>
                </div>

                {hospital.address && (
                  <p className="text-xs text-slate-400 mt-2 line-clamp-1">
                    {hospital.address}
                  </p>
                )}

                {/* Departments / Specializations */}
                {hospital.departments && hospital.departments.length > 0 && (
                  <div className="flex flex-wrap gap-1.5 mt-3">
                    {hospital.departments.map((dept, i) => (
                      <span
                        key={i}
                        className="text-[10px] font-medium bg-slate-900 text-slate-300 border border-slate-700/60 px-2 py-0.5 rounded-md"
                      >
                        {dept}
                      </span>
                    ))}
                  </div>
                )}
              </div>

              {/* Action & Contact Footer */}
              <div className="pt-3 border-t border-slate-700/40 flex items-center justify-between gap-2">
                {hospital.phone ? (
                  <a
                    href={`tel:${hospital.phone}`}
                    className="inline-flex items-center gap-1.5 text-xs text-slate-300 hover:text-white bg-slate-900 border border-slate-700 px-3 py-2 rounded-xl transition-colors font-mono min-h-[44px]"
                  >
                    <Phone className="h-3.5 w-3.5 text-emerald-400" />
                    <span>{hospital.phone}</span>
                  </a>
                ) : (
                  <span className="text-xs text-slate-500 italic">No Direct Line</span>
                )}

                <Link
                  href={`/paramedic/handover?hospitalId=${hospital.id}&hospitalName=${encodeURIComponent(hospital.name)}`}
                  className="inline-flex items-center gap-1.5 bg-rose-600 hover:bg-rose-500 text-white font-bold text-xs px-3.5 py-2 rounded-xl transition-colors shadow-md shadow-rose-600/20 min-h-[44px]"
                >
                  <span>Select for Handover</span>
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
