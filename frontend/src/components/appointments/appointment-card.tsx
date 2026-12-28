"use client";

import { cn } from "@/lib/utils";
import type { AppointmentDetail } from "@/types";
import { AppointmentStatusBadge } from "./status-badge";
import { Button } from "@/components/ui/button";
import { Calendar, Clock, Video, MapPin, User, Stethoscope } from "lucide-react";

interface AppointmentCardProps {
  appointment: AppointmentDetail;
  role: "patient" | "doctor";
  onCancel?: (id: string) => void;
  onReschedule?: (id: string) => void;
  onConfirm?: (id: string) => void;
  onComplete?: (id: string) => void;
  onCheckIn?: (id: string) => void;
  className?: string;
}

export function AppointmentCard({
  appointment,
  role,
  onCancel,
  onReschedule,
  onConfirm,
  onComplete,
  onCheckIn,
  className
}: AppointmentCardProps) {
  const isDoctor = role === "doctor";
  const TypeIcon = appointment.appointmentType === "TELEMEDICINE" ? Video : (appointment.appointmentType === "FOLLOW_UP" ? Stethoscope : MapPin);

  return (
    <div className={cn("bg-white rounded-xl shadow-xs border border-slate-200/80 p-5 flex flex-col gap-4 hover:border-slate-300 transition-colors", className)}>
      <div className="flex justify-between items-start">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-lg bg-sky-50 flex items-center justify-center text-sky-700 border border-sky-100/80 shrink-0">
            {isDoctor ? <User className="w-5 h-5" /> : <Stethoscope className="w-5 h-5" />}
          </div>
          <div>
            <h3 className="font-semibold text-navy-900 text-lg">
              {isDoctor ? `Patient: ${appointment.patientUserId || 'Unknown'}` : `Dr. ${appointment.doctorName}`}
            </h3>
            <div className="flex items-center gap-2 text-sm text-slate-500 mt-1">
              <TypeIcon className="w-4 h-4" />
              <span>{appointment.appointmentType.replace("_", " ")}</span>
            </div>
          </div>
        </div>
        <AppointmentStatusBadge status={appointment.status} />
      </div>

      <div className="grid grid-cols-2 gap-3 p-3 bg-slate-50 rounded-lg">
        <div className="flex items-center gap-2 text-sm text-navy-900">
          <Calendar className="w-4 h-4 text-slate-400" />
          <span>{appointment.date}</span>
        </div>
        <div className="flex items-center gap-2 text-sm text-navy-900">
          <Clock className="w-4 h-4 text-slate-400" />
          <span>{appointment.time} {appointment.endTime ? `- ${appointment.endTime}` : ''}</span>
        </div>
      </div>

      {appointment.reason && (
        <div className="text-sm">
          <span className="font-medium text-navy-900">Reason:</span> <span className="text-slate-600">{appointment.reason}</span>
        </div>
      )}

      <div className="flex flex-wrap gap-2 mt-auto pt-2">
        {role === "patient" && (appointment.status === "PENDING" || appointment.status === "CONFIRMED") && (
          <>
            {onCancel && <Button variant="danger" onClick={() => onCancel(appointment.id)}>Cancel</Button>}
            {onReschedule && <Button variant="secondary" onClick={() => onReschedule(appointment.id)}>Reschedule</Button>}
          </>
        )}

        {role === "doctor" && (
          <>
            {appointment.status === "PENDING" && onConfirm && (
              <Button onClick={() => onConfirm(appointment.id)}>Confirm</Button>
            )}
            {appointment.status === "CONFIRMED" && onCheckIn && (
              <Button onClick={() => onCheckIn(appointment.id)}>Check-In</Button>
            )}
            {appointment.status === "CHECKED_IN" && onComplete && (
              <Button onClick={() => onComplete(appointment.id)}>Complete</Button>
            )}
            {(appointment.status === "PENDING" || appointment.status === "CONFIRMED") && onCancel && (
              <Button variant="danger" onClick={() => onCancel(appointment.id)}>Cancel</Button>
            )}
          </>
        )}
      </div>
    </div>
  );
}
