"use client";

import { useState } from "react";
import { useMyAppointments, useCancelAppointment, useRescheduleAppointment } from "@/hooks/use-queries";
import { AppointmentCard } from "@/components/appointments/appointment-card";
import { Tabs } from "@/components/ui/tabs";
import { CancelModal } from "@/components/appointments/cancel-modal";
import { RescheduleModal } from "@/components/appointments/reschedule-modal";
import { Skeleton } from "@/components/ui/skeleton";
import { EmptyState } from "@/components/ui/states";
import { AlertCircle, Calendar, RefreshCw } from "lucide-react";
import Link from "next/link";
import { Button } from "@/components/ui/button";

export default function PatientAppointmentsPage() {
  const [activeTab, setActiveTab] = useState("upcoming");
  const [cancelId, setCancelId] = useState<string | null>(null);
  const [rescheduleId, setRescheduleId] = useState<string | null>(null);
  const [rescheduleDoctorId, setRescheduleDoctorId] = useState<string | null>(null);

  const statusMap: Record<string, string | undefined> = {
    upcoming: "PENDING,CONFIRMED,RESCHEDULED",
    completed: "COMPLETED",
    cancelled: "CANCELLED,NO_SHOW",
  };

  const { data: appointments, isLoading, isError, refetch } = useMyAppointments({ status: statusMap[activeTab] });
  const { mutateAsync: cancelAppt, isPending: isCancelling } = useCancelAppointment();
  const { mutateAsync: rescheduleAppt, isPending: isRescheduling } = useRescheduleAppointment();

  const filteredAppointments = (appointments ?? []).filter((appt) => {
    const filterStatuses = statusMap[activeTab]?.split(",") ?? [];
    if (!filterStatuses.length) return true;
    return filterStatuses.includes(appt.status);
  });

  const handleCancel = async () => {
    if (cancelId) {
      await cancelAppt(cancelId);
      setCancelId(null);
    }
  };

  const handleRescheduleConfirm = async (date: string, time: string) => {
    if (rescheduleId) {
      await rescheduleAppt({ id: rescheduleId, data: { date, time } });
      setRescheduleId(null);
      setRescheduleDoctorId(null);
    }
  };

  const tabs = [
    { key: "upcoming", label: "Upcoming" },
    { key: "completed", label: "Completed" },
    { key: "cancelled", label: "Cancelled" },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row justify-between items-start sm:items-center gap-4">
        <div>
          <h1 className="text-2xl font-bold text-navy-900">My Appointments</h1>
          <p className="text-slate-600">Manage your consultations and bookings</p>
        </div>
        <div className="flex items-center gap-3">
          <Button variant="secondary" onClick={() => void refetch()} className="text-xs">
            <RefreshCw className={`w-3.5 h-3.5 mr-1.5 ${isLoading ? "animate-spin" : ""}`} />
            Refresh
          </Button>
          <Link href="/patient/doctors">
            <Button><Calendar className="w-4 h-4 mr-2" /> Book New</Button>
          </Link>
        </div>
      </div>

      <div className="bg-white rounded-card shadow-sm border border-slate-200 overflow-hidden">
        <Tabs tabs={tabs} active={activeTab} onChange={setActiveTab} className="px-6 border-b border-mist" />
        
        <div className="p-6">
          {isError ? (
            <div className="rounded-xl border border-rose-200 bg-rose-50 p-6 text-center space-y-3" role="alert">
              <AlertCircle className="mx-auto h-8 w-8 text-rose-500" />
              <p className="text-sm font-semibold text-rose-800">Unable to load appointments from the server.</p>
              <p className="text-xs text-rose-600">Please check your connection and retry.</p>
              <button
                type="button"
                onClick={() => void refetch()}
                className="inline-flex items-center gap-1.5 rounded-lg bg-rose-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-rose-700 transition"
              >
                Retry
              </button>
            </div>
          ) : isLoading ? (
            <div className="grid md:grid-cols-2 gap-4">
              <Skeleton className="h-48 rounded-xl" />
              <Skeleton className="h-48 rounded-xl" />
            </div>
          ) : !filteredAppointments.length ? (
            <EmptyState 
              title="No appointments found" 
              body={`You have no ${activeTab} appointments.`}
              action={
                <Link href="/patient/doctors">
                  <Button variant="secondary" className="mt-2 text-xs">
                    Browse Available Doctors
                  </Button>
                </Link>
              }
            />
          ) : (
            <div className="grid lg:grid-cols-2 gap-6">
              {filteredAppointments.map(appt => (
                <AppointmentCard 
                  key={appt.id} 
                  appointment={appt as any} 
                  role="patient" 
                  onCancel={(id) => setCancelId(id)}
                  onReschedule={(id) => {
                    setRescheduleId(id);
                    setRescheduleDoctorId((appt as any).doctorId);
                  }}
                />
              ))}
            </div>
          )}
        </div>
      </div>

      <CancelModal 
        open={!!cancelId} 
        onClose={() => setCancelId(null)} 
        onConfirm={handleCancel}
        isLoading={isCancelling}
      />
      
      {rescheduleDoctorId && (
        <RescheduleModal 
          open={!!rescheduleId} 
          onClose={() => { setRescheduleId(null); setRescheduleDoctorId(null); }} 
          onConfirm={handleRescheduleConfirm}
          doctorId={rescheduleDoctorId}
          isLoading={isRescheduling}
        />
      )}
    </div>
  );
}
