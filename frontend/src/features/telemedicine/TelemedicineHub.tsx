"use client";

import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, CalendarClock, MessageCircle, Video } from "lucide-react";
import { Button } from "@/components/ui/button";
import { EmptyState, ErrorState } from "@/components/ui/states";
import {
  telemedicineService,
  type TelemedicineAppointment,
  type TelemedicineSession,
} from "@/services/telemedicine.service";

function readableDate(value: string) {
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(new Date(value));
}

export function TelemedicineHub({ role }: { role: "PATIENT" | "DOCTOR" }) {
  const queryClient = useQueryClient();
  const appointments = useQuery({
    queryKey: ["telemedicine-appointments"],
    queryFn: telemedicineService.appointments,
    refetchInterval: 30_000,
  });
  const sessions = useQuery({
    queryKey: ["telemedicine-sessions"],
    queryFn: telemedicineService.sessions,
    refetchInterval: 15_000,
  });
  const conversations = useQuery({
    queryKey: ["telemedicine-conversations"],
    queryFn: telemedicineService.conversations,
    refetchInterval: 15_000,
  });
  const provider = useQuery({
    queryKey: ["telemedicine-provider-status"],
    queryFn: telemedicineService.providerStatus,
  });
  const createSession = useMutation({
    mutationFn: telemedicineService.createSession,
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["telemedicine-sessions"] });
      await queryClient.invalidateQueries({ queryKey: ["telemedicine-appointments"] });
    },
  });

  if (appointments.error || sessions.error || conversations.error || provider.error) {
    return <ErrorState title="Telemedicine information is unavailable" body="Please refresh to try again." />;
  }

  const meetingRows = (appointments.data ?? []).filter(
    (item) => new Date(item.scheduledEnd).getTime() >= Date.now() - 15 * 60_000,
  );
  const savedSessions = sessions.data ?? [];
  const appointmentIdsWithSessions = new Set(savedSessions.map((session) => session.appointmentId));
  const listedAppointments = meetingRows.filter(
    (item) => !appointmentIdsWithSessions.has(item.appointmentId),
  );
  const activeConversations = conversations.data ?? [];
  const loading = appointments.isLoading || sessions.isLoading || conversations.isLoading;

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <header className="rounded-card border border-slate-200 bg-white p-6 shadow-sm">
        <div className="flex items-start gap-3">
          <span className="grid h-11 w-11 shrink-0 place-items-center rounded-xl bg-medical-50 text-medical-700">
            <Video aria-hidden className="h-5 w-5" />
          </span>
          <div>
            <p className="text-sm font-bold uppercase tracking-wide text-medical-700">
              Secure care workspace
            </p>
            <h1 className="mt-1 text-2xl font-black text-navy-900">Telemedicine</h1>
            <p className="mt-2 max-w-3xl text-sm leading-6 text-slate-600">
              Consultations and messages are linked to your existing video appointments.
              Only you and the assigned doctor can open their conversation.
            </p>
          </div>
        </div>
      </header>

      {provider.data && (
        <div role="status" className="rounded-xl border border-slate-200 bg-slate-50 p-4 text-sm text-slate-800 space-y-2.5">
          <div className="flex items-start gap-3">
            <AlertTriangle aria-hidden className="mt-0.5 h-5 w-5 shrink-0 text-amber-600" />
            <div>
              <p className="font-bold text-navy-900">Telemedicine Media &amp; Infrastructure Status</p>
              <p className="mt-1 text-xs text-slate-600">
                Real-time audio/video runs peer-to-peer via WebRTC signaling over authenticated WebSockets.
              </p>
            </div>
          </div>
          <div className="flex flex-wrap gap-2 text-xs">
            <span className="rounded-full bg-emerald-100 px-2.5 py-1 font-semibold text-emerald-900">
              WebRTC Signaling: {provider.data.signalingStatus || "OPERATIONAL"}
            </span>
            <span className="rounded-full bg-sky-100 px-2.5 py-1 font-semibold text-sky-900">
              STUN: {provider.data.stunStatus || "CONFIGURED"}
            </span>
            <span
              className={`rounded-full px-2.5 py-1 font-semibold ${
                provider.data.turnStatus === "CONNECTED"
                  ? "bg-emerald-100 text-emerald-900"
                  : "bg-amber-100 text-amber-950"
              }`}
            >
              TURN Relay: {provider.data.turnStatus || "NOT CONNECTED"}
            </span>
            <span className="rounded-full bg-slate-200 px-2.5 py-1 font-semibold text-slate-700">
              Recording: {provider.data.recordingStatus || "NOT CONNECTED"}
            </span>
            <span className="rounded-full bg-slate-200 px-2.5 py-1 font-semibold text-slate-700">
              Transcription: {provider.data.transcriptionStatus || "NOT CONNECTED"}
            </span>
            <span className="rounded-full bg-slate-200 px-2.5 py-1 font-semibold text-slate-700">
              Post-Call AI Summary: {provider.data.postCallSummaryStatus || "NOT CONNECTED"}
            </span>
          </div>
        </div>
      )}

      {createSession.error && (
        <p role="alert" className="rounded-lg bg-red-50 p-3 text-sm text-red-800">
          {createSession.error instanceof Error ? createSession.error.message : "Could not prepare the session."}
        </p>
      )}

      <section className="space-y-3">
        <div>
          <h2 className="text-xl font-bold text-navy-900">Upcoming video appointments</h2>
          <p className="mt-1 text-sm text-slate-600">Appointment dates and eligibility come from your MediNexus schedule.</p>
        </div>
        {loading ? (
          <div role="status" className="rounded-card bg-white p-5 text-sm text-slate-600">Loading appointments…</div>
        ) : listedAppointments.length === 0 ? (
          <EmptyState title="No eligible appointments" body="A verified doctor and an upcoming appointment with video consultation enabled are required." />
        ) : (
          <div className="grid gap-4 md:grid-cols-2">
            {listedAppointments.map((appointment) => (
              <AppointmentCard
                key={appointment.appointmentId}
                appointment={appointment}
                role={role}
                onCreate={() => createSession.mutate(appointment.appointmentId)}
                loading={createSession.isPending && createSession.variables === appointment.appointmentId}
              />
            ))}
          </div>
        )}
      </section>

      <section className="space-y-3">
        <div>
          <h2 className="text-xl font-bold text-navy-900">Consultation workspaces</h2>
          <p className="mt-1 text-sm text-slate-600">Includes the current session state and clinician-authored notes when available.</p>
        </div>
        {savedSessions.length === 0 ? (
          <EmptyState title="No consultation workspaces yet" body="Create one from an eligible appointment to access its secure conversation." />
        ) : (
          <div className="grid gap-4 md:grid-cols-2">
            {savedSessions.map((session) => (
              <SessionCard key={session.id} session={session} role={role} />
            ))}
          </div>
        )}
      </section>

      <section className="space-y-3">
        <h2 className="text-xl font-bold text-navy-900">Secure conversations</h2>
        {activeConversations.length === 0 ? (
          <p className="rounded-xl border border-dashed border-slate-300 bg-white p-4 text-sm text-slate-600">
            Conversations become available from a consultation workspace.
          </p>
        ) : (
          <div className="divide-y divide-slate-100 rounded-card border border-slate-200 bg-white">
            {activeConversations.map((conversation) => (
              <div key={conversation.id} className="flex flex-wrap items-center justify-between gap-3 p-4">
                <div>
                  <p className="font-semibold text-navy-900">
                    {role === "PATIENT" ? conversation.doctorName : conversation.patientName ?? "Patient"}
                  </p>
                  <p className="text-sm text-slate-600">
                    {conversation.lastMessage ?? "No messages yet"}
                    {conversation.unreadCount > 0 ? ` · ${conversation.unreadCount} unread` : ""}
                  </p>
                </div>
                {conversation.sessionId ? (
                  <Link href={`/consultation/${conversation.sessionId}`} className="text-sm font-semibold text-medical-700 underline underline-offset-2">
                    Open workspace
                  </Link>
                ) : <span className="text-xs text-slate-500">Session workspace unavailable</span>}
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}

function AppointmentCard({
  appointment,
  role,
  onCreate,
  loading,
}: {
  appointment: TelemedicineAppointment;
  role: "PATIENT" | "DOCTOR";
  onCreate: () => void;
  loading: boolean;
}) {
  return (
    <article className="rounded-card border border-slate-200 bg-white p-5 shadow-sm">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="font-bold text-navy-900">
            {role === "PATIENT" ? appointment.doctorName : appointment.patientName ?? "Patient"}
          </p>
          {role === "PATIENT" && <p className="text-sm text-slate-600">{appointment.doctorSpecialty}</p>}
          {appointment.hospitalName && <p className="mt-1 text-sm text-slate-600">{appointment.hospitalName}</p>}
        </div>
        <span className="rounded-full bg-blue-50 px-2.5 py-1 text-xs font-semibold text-blue-800">
          {appointment.appointmentStatus}
        </span>
      </div>
      <p className="mt-4 flex items-center gap-2 text-sm text-slate-700">
        <CalendarClock aria-hidden className="h-4 w-4 text-medical-700" />
        <time dateTime={appointment.scheduledStart}>{readableDate(appointment.scheduledStart)}</time>
      </p>
      <Button className="mt-5 w-full" onClick={onCreate} isLoading={loading}>
        Prepare consultation workspace
      </Button>
    </article>
  );
}

function SessionCard({ session, role }: { session: TelemedicineSession; role: "PATIENT" | "DOCTOR" }) {
  return (
    <article className="rounded-card border border-slate-200 bg-white p-5 shadow-sm">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="font-bold text-navy-900">
            {role === "PATIENT" ? session.doctorName : session.patientName ?? "Patient"}
          </p>
          {role === "PATIENT" && <p className="text-sm text-slate-600">{session.doctorSpecialty}</p>}
        </div>
        <span className="rounded-full bg-slate-100 px-2.5 py-1 text-xs font-semibold text-slate-800">
          {session.status.replaceAll("_", " ")}
        </span>
      </div>
      <p className="mt-3 text-sm text-slate-700">{readableDate(session.scheduledStart)}</p>
      <div className="mt-4 flex flex-wrap gap-2">
        <Link href={`/consultation/${session.id}`} className="inline-flex h-10 items-center gap-2 rounded-control bg-brand-600 px-4 text-sm font-semibold text-white hover:bg-brand-700 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-700">
          <MessageCircle aria-hidden className="h-4 w-4" />
          Open workspace
        </Link>
        <span className="inline-flex items-center rounded-control border border-slate-200 bg-slate-50 px-3 text-xs font-semibold text-slate-800">
          WebRTC Peer Signaling Ready
        </span>
      </div>
    </article>
  );
}
