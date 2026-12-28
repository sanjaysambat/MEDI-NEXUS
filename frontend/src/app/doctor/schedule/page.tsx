"use client";

import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import {
  Clock,
  Calendar,
  CheckCircle2,
  AlertCircle,
  Info,
  CalendarCheck2,
  CalendarX,
  Stethoscope,
  ShieldAlert,
  Trash2,
  Plus,
} from "lucide-react";
import { doctorService, type DoctorProfileData } from "@/services/doctor.service";
import { appointmentService, type DoctorScheduleExceptionItem } from "@/services/appointment.service";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import type { TimeSlot } from "@/types";

export default function DoctorSchedulePage() {
  const qc = useQueryClient();
  const todayStr = new Date().toISOString().split("T")[0];
  const [selectedDate, setSelectedDate] = useState(todayStr);
  const [editMode, setEditMode] = useState(false);

  // Form State for Doctor Profile Hours
  const [startHour, setStartHour] = useState<number>(9);
  const [endHour, setEndHour] = useState<number>(17);
  const [slotMinutes, setSlotMinutes] = useState<number>(30);
  const [consultationModes, setConsultationModes] = useState<string>("In-person");
  const [saveSuccess, setSaveSuccess] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);

  // 1. Fetch Doctor Profile (Hours & Slot Duration)
  const profileQuery = useQuery({
    queryKey: ["doctor-schedule-profile"],
    queryFn: async () => {
      const p = await doctorService.getOwnProfile();
      setStartHour(p.workStartHour);
      setEndHour(p.workEndHour);
      setSlotMinutes(p.slotMinutes);
      setConsultationModes(p.consultationModes);
      return p;
    },
    staleTime: 60_000,
  });

  const doctorId = profileQuery.data?.id;

  // 2. Fetch Doctor Availability Slots for Selected Date (Real API v2 Data)
  const availabilityQuery = useQuery({
    queryKey: ["doctor-availability-slots", doctorId, selectedDate],
    queryFn: () => appointmentService.getDoctorAvailability(doctorId!, selectedDate),
    enabled: Boolean(doctorId && selectedDate),
  });

  // 3. Fetch Doctor Schedule Exceptions (Leave & Unavailability)
  const exceptionsQuery = useQuery({
    queryKey: ["doctor-schedule-exceptions", doctorId],
    queryFn: () => appointmentService.listDoctorExceptions(doctorId!),
    enabled: Boolean(doctorId),
  });

  const [leaveDate, setLeaveDate] = useState("");
  const [leaveReason, setLeaveReason] = useState("");
  const [leaveError, setLeaveError] = useState<string | null>(null);

  const addLeaveMutation = useMutation({
    mutationFn: async () => {
      if (!leaveDate) throw new Error("Please select a date for leave.");
      return appointmentService.createDoctorException(doctorId!, {
        exceptionDate: leaveDate,
        reason: leaveReason || "Doctor Leave",
        isAvailable: false,
      });
    },
    onSuccess: () => {
      setLeaveDate("");
      setLeaveReason("");
      setLeaveError(null);
      void qc.invalidateQueries({ queryKey: ["doctor-schedule-exceptions", doctorId] });
      void qc.invalidateQueries({ queryKey: ["doctor-availability-slots", doctorId] });
    },
    onError: (err: any) => {
      setLeaveError(err.message || "Failed to record leave exception.");
    },
  });

  const deleteLeaveMutation = useMutation({
    mutationFn: (exceptionId: string) => appointmentService.deleteDoctorException(exceptionId),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["doctor-schedule-exceptions", doctorId] });
      void qc.invalidateQueries({ queryKey: ["doctor-availability-slots", doctorId] });
    },
  });

  // Profile Hours Update Mutation
  const updateHoursMutation = useMutation({
    mutationFn: async () => {
      if (startHour >= endHour) {
        throw new Error("Start hour must be earlier than end hour.");
      }
      return doctorService.updateOwnProfile({
        workStartHour: Number(startHour),
        workEndHour: Number(endHour),
        slotMinutes: Number(slotMinutes),
        consultationModes,
      });
    },
    onSuccess: () => {
      setSaveSuccess(true);
      setSaveError(null);
      setEditMode(false);
      void qc.invalidateQueries({ queryKey: ["doctor-schedule-profile"] });
      void qc.invalidateQueries({ queryKey: ["doctor-availability-slots"] });
      setTimeout(() => setSaveSuccess(false), 4000);
    },
    onError: (err: any) => {
      setSaveError(err.message || "Failed to update practitioner working hours.");
    },
  });

  const slots: TimeSlot[] = availabilityQuery.data ?? [];
  const availableSlots = slots.filter((s) => s.available);
  const bookedSlots = slots.filter((s) => !s.available);
  const occupancyPercent = slots.length > 0 ? Math.round((bookedSlots.length / slots.length) * 100) : 0;

  if (profileQuery.isLoading) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-28 rounded-2xl" />
        <Skeleton className="h-64 rounded-2xl" />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 tracking-tight">
            Practitioner Schedule & Availability
          </h1>
          <p className="text-sm text-slate-600">
            Configure working hours, slot intervals, and inspect real-time appointment slot occupancy.
          </p>
        </div>

        <div className="flex items-center gap-2">
          {editMode ? (
            <>
              <Button
                variant="ghost"
                size="sm"
                onClick={() => {
                  setEditMode(false);
                  if (profileQuery.data) {
                    setStartHour(profileQuery.data.workStartHour);
                    setEndHour(profileQuery.data.workEndHour);
                    setSlotMinutes(profileQuery.data.slotMinutes);
                    setConsultationModes(profileQuery.data.consultationModes);
                  }
                }}
              >
                Cancel
              </Button>
              <Button
                size="sm"
                onClick={() => updateHoursMutation.mutate()}
                isLoading={updateHoursMutation.isPending}
              >
                Save Working Hours
              </Button>
            </>
          ) : (
            <Button size="sm" onClick={() => setEditMode(true)}>
              Edit Consultation Hours
            </Button>
          )}
        </div>
      </div>

      {saveSuccess && (
        <div className="rounded-xl bg-emerald-50 border border-emerald-200 p-4 text-xs font-semibold text-emerald-900 flex items-center gap-2">
          <CheckCircle2 className="h-4 w-4 text-emerald-600 shrink-0" />
          <span>Working consultation hours and slot interval updated successfully.</span>
        </div>
      )}

      {saveError && (
        <div className="rounded-xl bg-rose-50 border border-rose-200 p-4 text-xs font-semibold text-rose-900 flex items-center gap-2">
          <AlertCircle className="h-4 w-4 text-rose-600 shrink-0" />
          <span>{saveError}</span>
        </div>
      )}

      {/* Grid: Working Hours Configuration & Daily Occupancy */}
      <div className="grid gap-6 lg:grid-cols-[1fr_1.4fr]">
        {/* Working Hours Card */}
        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-5">
          <div className="flex items-center justify-between pb-3 border-b border-slate-100">
            <div>
              <h2 className="text-sm font-bold text-slate-900">Standard Working Hours</h2>
              <p className="text-xs text-slate-500">Synchronized with doctor profile</p>
            </div>
            <Clock className="h-5 w-5 text-sky-600" />
          </div>

          <div className="space-y-4 text-xs">
            <div>
              <label className="block text-slate-600 font-semibold mb-1">Shift Start Time</label>
              {editMode ? (
                <select
                  value={startHour}
                  onChange={(e) => setStartHour(Number(e.target.value))}
                  className="w-full rounded-lg border border-slate-300 p-2 text-xs text-slate-900 focus:border-sky-500 focus:outline-none"
                >
                  {Array.from({ length: 24 }).map((_, i) => (
                    <option key={i} value={i}>
                      {String(i).padStart(2, "0")}:00 ({i < 12 ? `${i || 12} AM` : `${i === 12 ? 12 : i - 12} PM`})
                    </option>
                  ))}
                </select>
              ) : (
                <div className="rounded-xl bg-slate-50 border border-slate-100 p-3 font-bold text-slate-900">
                  {String(startHour).padStart(2, "0")}:00
                </div>
              )}
            </div>

            <div>
              <label className="block text-slate-600 font-semibold mb-1">Shift End Time</label>
              {editMode ? (
                <select
                  value={endHour}
                  onChange={(e) => setEndHour(Number(e.target.value))}
                  className="w-full rounded-lg border border-slate-300 p-2 text-xs text-slate-900 focus:border-sky-500 focus:outline-none"
                >
                  {Array.from({ length: 24 }).map((_, i) => (
                    <option key={i} value={i}>
                      {String(i).padStart(2, "0")}:00 ({i < 12 ? `${i || 12} AM` : `${i === 12 ? 12 : i - 12} PM`})
                    </option>
                  ))}
                </select>
              ) : (
                <div className="rounded-xl bg-slate-50 border border-slate-100 p-3 font-bold text-slate-900">
                  {String(endHour).padStart(2, "0")}:00
                </div>
              )}
            </div>

            <div>
              <label className="block text-slate-600 font-semibold mb-1">Slot Duration (Minutes)</label>
              {editMode ? (
                <select
                  value={slotMinutes}
                  onChange={(e) => setSlotMinutes(Number(e.target.value))}
                  className="w-full rounded-lg border border-slate-300 p-2 text-xs text-slate-900 focus:border-sky-500 focus:outline-none"
                >
                  <option value={15}>15 Minutes</option>
                  <option value={20}>20 Minutes</option>
                  <option value={30}>30 Minutes</option>
                  <option value={45}>45 Minutes</option>
                  <option value={60}>60 Minutes</option>
                </select>
              ) : (
                <div className="rounded-xl bg-slate-50 border border-slate-100 p-3 font-bold text-slate-900">
                  {slotMinutes} Minutes per appointment
                </div>
              )}
            </div>

            <div>
              <label className="block text-slate-600 font-semibold mb-1">Consultation Modes</label>
              {editMode ? (
                <select
                  value={consultationModes}
                  onChange={(e) => setConsultationModes(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 p-2 text-xs text-slate-900 focus:border-sky-500 focus:outline-none"
                >
                  <option value="Both">In-person & Virtual Telemedicine (Both)</option>
                  <option value="In-person">In-person Only</option>
                  <option value="Video">Virtual Telemedicine Only</option>
                </select>
              ) : (
                <div className="rounded-xl bg-slate-50 border border-slate-100 p-3 font-bold text-slate-900">
                  {consultationModes}
                </div>
              )}
            </div>
          </div>

          {/* Honest Notice Regarding Leave / Exceptions */}
          <div className="rounded-xl bg-sky-50/70 border border-sky-100 p-3.5 text-[11px] text-sky-900 leading-relaxed flex items-start gap-2.5">
            <Info className="h-4 w-4 text-sky-600 shrink-0 mt-0.5" />
            <div>
              <p className="font-bold">Hospital Calendar Integration Note</p>
              <p className="mt-0.5 text-sky-800">
                Full-day schedule exceptions and holiday calendars are managed via hospital administrative scheduling in MediNexus API v2. Working consultation hours and slot durations are synchronized directly with your verified doctor profile.
              </p>
            </div>
          </div>
        </div>

        {/* Real Slot Occupancy & Availability Breakdown */}
        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-5">
          <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 pb-3 border-b border-slate-100">
            <div>
              <h2 className="text-sm font-bold text-slate-900">Slot Occupancy & Schedule Grid</h2>
              <p className="text-xs text-slate-500">Live slot states generated by appointment engine</p>
            </div>

            <div className="flex items-center gap-2">
              <label htmlFor="schedule-target-date" className="text-xs font-semibold text-slate-600">
                Date:
              </label>
              <input
                id="schedule-target-date"
                type="date"
                value={selectedDate}
                onChange={(e) => setSelectedDate(e.target.value)}
                className="rounded-lg border border-slate-300 px-2.5 py-1 text-xs text-slate-900 focus:border-sky-500 focus:outline-none"
              />
            </div>
          </div>

          {/* Occupancy Stats */}
          <div className="grid grid-cols-3 gap-3">
            <div className="rounded-xl bg-slate-50 p-3 border border-slate-100 text-center">
              <span className="text-[11px] font-semibold text-slate-500 uppercase block">Total Slots</span>
              <strong className="text-lg text-slate-900">{slots.length}</strong>
            </div>
            <div className="rounded-xl bg-emerald-50 p-3 border border-emerald-100 text-center">
              <span className="text-[11px] font-semibold text-emerald-700 uppercase block">Available</span>
              <strong className="text-lg text-emerald-800">{availableSlots.length}</strong>
            </div>
            <div className="rounded-xl bg-rose-50 p-3 border border-rose-100 text-center">
              <span className="text-[11px] font-semibold text-rose-700 uppercase block">Booked</span>
              <strong className="text-lg text-rose-800">{bookedSlots.length}</strong>
            </div>
          </div>

          {/* Occupancy Progress Bar */}
          <div className="space-y-1">
            <div className="flex justify-between text-xs text-slate-600">
              <span>Appointment Occupancy Rate</span>
              <span className="font-bold text-slate-900">{occupancyPercent}%</span>
            </div>
            <div className="h-2 rounded-full bg-slate-100 overflow-hidden">
              <div
                className="h-full bg-sky-600 transition-all duration-300"
                style={{ width: `${occupancyPercent}%` }}
              />
            </div>
          </div>

          {/* Slot Grid */}
          <div className="space-y-3 pt-2">
            <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500">
              Generated Consultation Slots ({selectedDate})
            </h3>

            {availabilityQuery.isLoading ? (
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                {Array.from({ length: 8 }).map((_, i) => (
                  <Skeleton key={i} className="h-12 rounded-xl" />
                ))}
              </div>
            ) : !slots.length ? (
              <div className="rounded-xl border border-dashed border-slate-200 p-8 text-center text-xs text-slate-400">
                No appointment slots generated for this date. Check working hours or administrative calendar.
              </div>
            ) : (
              <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 gap-2 max-h-80 overflow-y-auto pr-1">
                {slots.map((slot, idx) => (
                  <div
                    key={idx}
                    className={`rounded-xl p-2.5 text-xs border flex items-center justify-between transition ${
                      slot.available
                        ? "bg-emerald-50/50 border-emerald-200 text-emerald-900"
                        : "bg-rose-50/50 border-rose-200 text-rose-900"
                    }`}
                  >
                    <div>
                      <span className="font-bold block">{slot.time}</span>
                      <span className="text-[10px] text-slate-500">
                        {slot.available ? "Open Slot" : "Occupied"}
                      </span>
                    </div>
                    {slot.available ? (
                      <CalendarCheck2 className="h-4 w-4 text-emerald-600 shrink-0" />
                    ) : (
                      <CalendarX className="h-4 w-4 text-rose-600 shrink-0" />
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Doctor Leave & Unavailability Exceptions Card */}
      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-5">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 pb-3 border-b border-slate-100">
          <div>
            <h2 className="text-sm font-bold text-slate-900">Doctor Leave & Unavailability Schedule</h2>
            <p className="text-xs text-slate-500">
              Record planned leave or unavailability to block appointment booking and rescheduling.
            </p>
          </div>
        </div>

        {leaveError && (
          <div className="rounded-xl bg-rose-50 border border-rose-200 p-3 text-xs font-semibold text-rose-900 flex items-center gap-2">
            <AlertCircle className="h-4 w-4 text-rose-600 shrink-0" />
            <span>{leaveError}</span>
          </div>
        )}

        {/* Add Leave Form */}
        <div className="flex flex-col sm:flex-row items-end gap-3 p-4 rounded-xl bg-slate-50 border border-slate-200">
          <div className="w-full sm:w-48">
            <label className="block text-2xs font-semibold text-slate-600 mb-1">Leave Date</label>
            <input
              type="date"
              value={leaveDate}
              onChange={(e) => setLeaveDate(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-xs text-slate-900 focus:border-sky-500 focus:outline-none"
            />
          </div>
          <div className="w-full sm:flex-1">
            <label className="block text-2xs font-semibold text-slate-600 mb-1">Reason / Description</label>
            <input
              type="text"
              placeholder="e.g. Annual Medical Conference, Personal Leave"
              value={leaveReason}
              onChange={(e) => setLeaveReason(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-xs text-slate-900 focus:border-sky-500 focus:outline-none"
            />
          </div>
          <Button
            size="sm"
            onClick={() => addLeaveMutation.mutate()}
            isLoading={addLeaveMutation.isPending}
            disabled={!leaveDate}
            className="shrink-0"
          >
            <Plus className="h-3.5 w-3.5 mr-1" />
            Record Leave
          </Button>
        </div>

        {/* Recorded Leaves Table / List */}
        <div className="space-y-2">
          <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500">
            Active Leave Dates
          </h3>
          {exceptionsQuery.isLoading ? (
            <Skeleton className="h-16 rounded-xl" />
          ) : !exceptionsQuery.data?.length ? (
            <div className="rounded-xl border border-dashed border-slate-200 p-6 text-center text-xs text-slate-400">
              No leave dates or schedule exceptions recorded.
            </div>
          ) : (
            <div className="divide-y divide-slate-100 rounded-xl border border-slate-200 overflow-hidden">
              {exceptionsQuery.data.map((item) => (
                <div key={item.id} className="flex items-center justify-between p-3.5 bg-white hover:bg-slate-50 text-xs">
                  <div className="flex items-center gap-3">
                    <span className="font-bold text-slate-900">{item.exceptionDate}</span>
                    <span className="text-slate-600">{item.reason || "Doctor Leave"}</span>
                    <span className="rounded-full bg-rose-50 px-2 py-0.5 text-2xs font-bold text-rose-700 border border-rose-200">
                      Unavailable
                    </span>
                  </div>
                  <button
                    onClick={() => deleteLeaveMutation.mutate(item.id)}
                    disabled={deleteLeaveMutation.isPending}
                    className="p-1.5 text-slate-400 hover:text-rose-600 rounded-lg hover:bg-rose-50 transition"
                    title="Remove Leave Exception"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
