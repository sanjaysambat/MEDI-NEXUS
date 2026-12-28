"use client";

import { useEffect, useState } from "react";
import {
  Truck,
  Phone,
  MapPin,
  CheckCircle2,
  AlertCircle,
  Radio,
  Filter,
  Info,
  ShieldCheck,
} from "lucide-react";
import {
  paramedicService,
} from "@/services/paramedic.service";
import {
  type AmbulanceResource,
} from "@/services/emergency.service";

export default function ParamedicAmbulancesPage() {
  const [ambulances, setAmbulances] = useState<AmbulanceResource[]>([]);
  const [loading, setLoading] = useState(true);
  const [selectedCity, setSelectedCity] = useState("");
  const [selectedServiceType, setSelectedServiceType] = useState("");

  const gpsNotice = paramedicService.getAmbulanceGpsNotice();

  const loadAmbulances = async () => {
    setLoading(true);
    try {
      const data = await paramedicService.getAmbulanceUnits({
        city: selectedCity || undefined,
        serviceType: selectedServiceType || undefined,
      });
      setAmbulances(data);
    } catch {
      setAmbulances([]);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAmbulances();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedCity, selectedServiceType]);

  return (
    <div className="space-y-6">
      {/* ── Page Header ── */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 border-b border-slate-800 pb-4">
        <div>
          <div className="flex items-center gap-2">
            <Truck className="h-6 w-6 text-rose-500" />
            <h1 className="text-xl sm:text-2xl font-black text-white tracking-tight">
              Emergency Ambulance Fleet & Unit Availability
            </h1>
          </div>
          <p className="text-sm text-slate-400 mt-1">
            Registered Advanced Life Support (ALS) and Basic Life Support (BLS) units, station base, and sector coverage.
          </p>
        </div>
      </div>

      {/* ── Truthful Disclaimers ── */}
      <div className="space-y-2">
        <div className="p-3.5 rounded-xl bg-slate-950 border border-slate-800 flex items-center gap-3 text-xs text-slate-400">
          <Info className="h-5 w-5 shrink-0 text-sky-400" />
          <span>{gpsNotice}</span>
        </div>
        <div className="p-3 rounded-xl bg-slate-950/70 border border-slate-800/80 flex items-center gap-2 text-xs text-slate-500">
          <Radio className="h-4 w-4 shrink-0 text-slate-400" />
          <span>CAD / 108 automated dispatch integration is not connected. Dispatch coordination operates via verified radio / telephone protocols.</span>
        </div>
      </div>

      {/* ── Filters ── */}
      <div className="bg-slate-800/80 rounded-2xl p-4 sm:p-5 border border-slate-700/60 shadow-lg">
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div>
            <label className="text-[11px] font-bold text-slate-400 block mb-1">
              Sector / City Filter:
            </label>
            <select
              value={selectedCity}
              onChange={(e) => setSelectedCity(e.target.value)}
              className="w-full bg-slate-900 border border-slate-700 rounded-xl px-3 py-2.5 text-xs text-white focus:ring-2 focus:ring-rose-500 min-h-[44px]"
            >
              <option value="">All Regions / Sectors</option>
              <option value="Bengaluru">Bengaluru</option>
              <option value="Mumbai">Mumbai</option>
              <option value="Delhi">Delhi NCR</option>
              <option value="Hyderabad">Hyderabad</option>
              <option value="Chennai">Chennai</option>
            </select>
          </div>

          <div>
            <label className="text-[11px] font-bold text-slate-400 block mb-1">
              Service Capability:
            </label>
            <select
              value={selectedServiceType}
              onChange={(e) => setSelectedServiceType(e.target.value)}
              className="w-full bg-slate-900 border border-slate-700 rounded-xl px-3 py-2.5 text-xs text-white focus:ring-2 focus:ring-rose-500 min-h-[44px]"
            >
              <option value="">All Capabilities (ALS & BLS)</option>
              <option value="ALS">Advanced Life Support (ALS)</option>
              <option value="BLS">Basic Life Support (BLS)</option>
              <option value="NEONATAL">Neonatal Intensive Care</option>
              <option value="PATIENT_TRANSPORT">Patient Transport Service</option>
            </select>
          </div>
        </div>
      </div>

      {/* ── Fleet List ── */}
      {loading ? (
        <div className="p-12 text-center text-slate-400">
          <div className="animate-spin h-8 w-8 border-2 border-rose-500 border-t-transparent rounded-full mx-auto mb-3" />
          <p className="text-xs">Querying ambulance telemetry directory...</p>
        </div>
      ) : ambulances.length === 0 ? (
        /* Empty State */
        <div className="bg-slate-800/40 rounded-2xl p-12 border border-dashed border-slate-800 text-center">
          <Truck className="h-12 w-12 text-slate-600 mx-auto mb-3" />
          <h3 className="text-base font-bold text-slate-300">No ambulance units found</h3>
          <p className="text-xs text-slate-500 max-w-md mx-auto mt-1">
            No registered ambulance units found matching your sector or capability filters.
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {ambulances.map((unit) => {
            const isAvailable = unit.availabilityStatus === "AVAILABLE";
            return (
              <div
                key={unit.id}
                className="bg-slate-800/70 border border-slate-700/60 rounded-2xl p-5 hover:border-slate-600 transition-all flex flex-col justify-between space-y-4"
              >
                <div>
                  <div className="flex items-start justify-between gap-2 mb-2">
                    <div className="flex items-center gap-2">
                      <div className="h-9 w-9 rounded-xl bg-slate-900 flex items-center justify-center text-rose-400 border border-slate-700">
                        <Truck className="h-5 w-5" />
                      </div>
                      <div>
                        <h3 className="font-bold text-white text-sm">{unit.providerName}</h3>
                        <span className="text-[11px] font-mono text-slate-400">
                          Unit #{unit.id.slice(0, 8)}
                        </span>
                      </div>
                    </div>

                    <span
                      className={`text-[10px] font-bold px-2 py-0.5 rounded border ${
                        isAvailable
                          ? "bg-emerald-950/60 text-emerald-400 border-emerald-800/60"
                          : "bg-slate-800 text-slate-400 border-slate-700"
                      }`}
                    >
                      {unit.availabilityStatus || "STANDBY"}
                    </span>
                  </div>

                  <div className="space-y-1.5 mt-3 text-xs">
                    <div className="flex items-center justify-between">
                      <span className="text-slate-400">Service Level:</span>
                      <span className="font-bold text-rose-400 bg-rose-950/40 border border-rose-800/40 px-2 py-0.5 rounded text-[11px]">
                        {unit.serviceType || "BLS"}
                      </span>
                    </div>

                    <div className="flex items-center justify-between">
                      <span className="text-slate-400">Coverage Sector:</span>
                      <span className="text-slate-200 font-medium">
                        {unit.coverageArea || unit.city || "Urban Metropolitan"}
                      </span>
                    </div>

                    <div className="flex items-center justify-between">
                      <span className="text-slate-400">Dispatch Status:</span>
                      <span className="text-slate-400 font-mono text-[11px]">
                        Voice / Radio Only
                      </span>
                    </div>
                  </div>
                </div>

                <div className="pt-3 border-t border-slate-700/40 flex items-center justify-between">
                  {unit.contactPhone ? (
                    <a
                      href={`tel:${unit.contactPhone}`}
                      className="inline-flex items-center gap-1.5 text-xs text-slate-300 hover:text-white bg-slate-900 border border-slate-700 px-3 py-2 rounded-xl transition-colors font-mono min-h-[44px]"
                    >
                      <Phone className="h-3.5 w-3.5 text-emerald-400" />
                      <span>{unit.contactPhone}</span>
                    </a>
                  ) : (
                    <span className="text-xs text-slate-500 italic">No Direct Radio Phone</span>
                  )}

                  <span className="text-[10px] text-slate-500 uppercase tracking-wider font-bold">
                    {unit.verificationStatus || "VERIFIED"}
                  </span>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
