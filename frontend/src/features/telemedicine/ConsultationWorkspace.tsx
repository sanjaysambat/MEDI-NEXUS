"use client";

import Link from "next/link";
import { FormEvent, useEffect, useRef, useState } from "react";
import { useParams } from "next/navigation";
import {
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import {
  Activity,
  AlertTriangle,
  MessageCircle,
  Mic,
  MicOff,
  Paperclip,
  PhoneOff,
  RefreshCw,
  Send,
  User,
  Video,
  VideoOff,
  Wifi,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/field";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { useAuthStore } from "@/store/auth-store";
import {
  telemedicineService,
  type TelemedicineClinicalNote,
} from "@/services/telemedicine.service";
import { useWebRTC, type WebRTCConnectionStatus, type WebRTCDiagnostics } from "./useWebRTC";

const NOTE_FIELDS = [
  ["chiefComplaint", "Chief complaint"],
  ["symptoms", "Symptoms"],
  ["observations", "Observations"],
  ["assessment", "Assessment"],
  ["plan", "Plan"],
  ["followUp", "Follow-up"],
] as const;

type NoteForm = Record<(typeof NOTE_FIELDS)[number][0], string>;

function formatTime(value: string) {
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(new Date(value));
}

export function ConsultationWorkspace() {
  const params = useParams<{ sessionId: string }>();
  const sessionId = params.sessionId;
  const user = useAuthStore((state) => state.session?.user);
  const token = useAuthStore((state) => state.session?.accessToken) ?? null;
  const isDoctor = user?.role === "DOCTOR";
  const userRole = isDoctor ? "DOCTOR" : "PATIENT";
  const queryClient = useQueryClient();
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [note, setNote] = useState<NoteForm>({
    chiefComplaint: "",
    symptoms: "",
    observations: "",
    assessment: "",
    plan: "",
    followUp: "",
  });

  const session = useQuery({
    queryKey: ["telemedicine-session", sessionId],
    queryFn: () => telemedicineService.session(sessionId),
  });
  const clinicalNote = useQuery({
    queryKey: ["telemedicine-clinical-note", sessionId],
    queryFn: () => telemedicineService.clinicalNote(sessionId),
    enabled: Boolean(session.data),
  });
  useEffect(() => {
    if (clinicalNote.data) {
      setNote(noteFromData(clinicalNote.data));
    }
  }, [clinicalNote.data]);

  const createConversation = useMutation({
    mutationFn: () => {
      if (!session.data) throw new Error("Session is not loaded.");
      return telemedicineService.createConversation(session.data.appointmentId);
    },
    onSuccess: (result) => setConversationId(result.id),
  });
  const saveNote = useMutation({
    mutationFn: () => telemedicineService.saveClinicalNote(sessionId, note),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["telemedicine-clinical-note", sessionId] });
      await queryClient.invalidateQueries({ queryKey: ["telemedicine-sessions"] });
    },
  });
  const endSession = useMutation({
    mutationFn: () => telemedicineService.endSession(sessionId),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["telemedicine-session", sessionId] });
      await queryClient.invalidateQueries({ queryKey: ["telemedicine-sessions"] });
    },
  });

  const sessionData = session.data;
  const isJoinable = Boolean(
    sessionData &&
      sessionData.status !== "CANCELLED" &&
      sessionData.status !== "COMPLETED" &&
      sessionData.status !== "EXPIRED"
  );

  const joinInfo = useQuery({
    queryKey: ["telemedicine-join", sessionId],
    queryFn: () => telemedicineService.joinSession(sessionId),
    enabled: isJoinable,
    staleTime: 60_000,
    retry: false,
  });

  const otherPartyName = isDoctor
    ? sessionData?.patientName ?? "Patient"
    : sessionData?.doctorName ?? "Doctor";

  const {
    localStream,
    remoteStream,
    connectionStatus,
    peerJoined,
    peerName,
    isAudioMuted,
    isVideoOff,
    audioOnlyFallback,
    deviceNotice,
    reconnectAttempt,
    diagnostics,
    errorMessage: mediaError,
    toggleAudio,
    toggleVideo,
    endCall,
    retry: retryMedia,
    startAudioOnly,
  } = useWebRTC({
    sessionId,
    token,
    signalingToken: joinInfo.data?.signalingToken,
    initialIceServers: joinInfo.data?.iceServers,
    userRole,
    enabled: isJoinable,
    onCallEnded: () => {
      if (isDoctor) endSession.mutate();
    },
  });

  if (session.isLoading) {
    return <div role="status" className="rounded-card bg-white p-6 text-sm text-slate-600">Loading consultation workspace…</div>;
  }
  if (session.error || !session.data) {
    return <ErrorState title="Consultation workspace unavailable" body="You may not be a participant in this appointment, or the session may no longer exist." />;
  }

  const currentSession = session.data;

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <header className="rounded-card border border-slate-200 bg-white p-6 shadow-sm">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <p className="text-sm font-bold uppercase tracking-wide text-medical-700">Appointment-linked workspace</p>
            <h1 className="mt-1 text-2xl font-black text-navy-900">Consultation Room</h1>
            <p className="mt-2 text-sm text-slate-700">
              {isDoctor ? currentSession.patientName ?? "Patient" : currentSession.doctorName}
              {!isDoctor && ` · ${currentSession.doctorSpecialty}`}
              {currentSession.hospitalName && ` · ${currentSession.hospitalName}`}
            </p>
            <p className="mt-1 text-sm text-slate-600">
              Scheduled <time dateTime={currentSession.scheduledStart}>{formatTime(currentSession.scheduledStart)}</time>
              {" · "}Status: <span className="font-semibold text-navy-900">{currentSession.status.replaceAll("_", " ")}</span>
            </p>
          </div>
          <span
            className={`inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-xs font-bold uppercase tracking-wider ${
              connectionStatus === "connected"
                ? "bg-emerald-50 text-emerald-800 border border-emerald-300"
                : connectionStatus === "connecting" || connectionStatus === "requesting_devices" || connectionStatus === "reconnecting"
                ? "bg-sky-50 text-sky-800 border border-sky-300 animate-pulse"
                : connectionStatus === "permission_denied" || connectionStatus === "error" || connectionStatus === "failed"
                ? "bg-red-50 text-red-800 border border-red-300"
                : "bg-amber-50 text-amber-900 border border-amber-300"
            }`}
          >
            <span
              className={`h-2 w-2 rounded-full ${
                connectionStatus === "connected"
                  ? "bg-emerald-500"
                  : connectionStatus === "connecting" || connectionStatus === "reconnecting"
                  ? "bg-sky-500"
                  : connectionStatus === "permission_denied" || connectionStatus === "error" || connectionStatus === "failed"
                  ? "bg-red-500"
                  : "bg-amber-500"
              }`}
            />
            {connectionStatus === "connected"
              ? "Live Call Active"
              : connectionStatus === "reconnecting"
              ? `Reconnecting (${reconnectAttempt}/3)…`
              : connectionStatus === "connecting"
              ? "Connecting Media…"
              : connectionStatus === "requesting_devices"
              ? "Requesting Devices…"
              : connectionStatus === "permission_denied"
              ? "Permission Denied"
              : connectionStatus === "failed"
              ? "Connection Failed"
              : connectionStatus === "error"
              ? "Media Error"
              : "Room Ready"}
          </span>
        </div>
      </header>

      {/* Main Two-Column Layout */}
      <div className="grid items-start gap-6 lg:grid-cols-[1.15fr_0.85fr]">
        {/* Left Column: WebRTC Video Viewport & Clinical Notes */}
        <div className="space-y-6">
          <VideoViewport
            localStream={localStream}
            remoteStream={remoteStream}
            connectionStatus={connectionStatus}
            peerJoined={peerJoined}
            peerName={peerName}
            isAudioMuted={isAudioMuted}
            isVideoOff={isVideoOff}
            audioOnlyFallback={audioOnlyFallback}
            deviceNotice={deviceNotice}
            reconnectAttempt={reconnectAttempt}
            diagnostics={diagnostics}
            errorMessage={mediaError}
            toggleAudio={toggleAudio}
            toggleVideo={toggleVideo}
            endCall={endCall}
            retry={retryMedia}
            startAudioOnly={startAudioOnly}
            isDoctor={isDoctor}
            otherPartyName={otherPartyName}
          />

          <div className="flex items-center justify-between px-1">
            <Link
              href="/emergency"
              className="inline-flex items-center gap-1.5 text-xs font-bold text-red-600 hover:text-red-700 underline underline-offset-2"
            >
              <AlertTriangle className="h-3.5 w-3.5" />
              Emergency Healthcare Resources
            </Link>
            {endSession.error && (
              <p role="alert" className="text-xs text-red-600">
                {endSession.error.message}
              </p>
            )}
          </div>

          <ClinicalNotes
            note={note}
            onChange={setNote}
            isDoctor={isDoctor}
            existing={clinicalNote.data}
            error={clinicalNote.error || saveNote.error}
            isLoading={clinicalNote.isLoading}
            isSaving={saveNote.isPending}
            onSave={() => saveNote.mutate()}
          />
        </div>

        {/* Right Column: Secure Text Messaging */}
        <section className="space-y-4 rounded-card border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="flex items-center gap-2 text-lg font-bold text-navy-900">
                <MessageCircle aria-hidden className="h-5 w-5 text-medical-700" />
                Consultation Chat
              </h2>
              <p className="mt-1 text-xs text-slate-500">
                End-to-end encrypted messaging · Consultation participants only
              </p>
            </div>
            {!conversationId && (
              <Button
                variant="secondary"
                size="sm"
                isLoading={createConversation.isPending}
                onClick={() => createConversation.mutate()}
              >
                Open Chat
              </Button>
            )}
          </div>
          {createConversation.error && (
            <p role="alert" className="rounded-lg bg-red-50 p-3 text-sm text-red-800">
              {createConversation.error.message}
            </p>
          )}
          {conversationId ? (
            <Chat conversationId={conversationId} />
          ) : (
            <EmptyState
              title="Chat not connected"
              body="Open the consultation chat to exchange text messages during this video appointment."
            />
          )}
        </section>
      </div>
    </div>
  );
}

function VideoViewport({
  localStream,
  remoteStream,
  connectionStatus,
  peerJoined,
  peerName,
  isAudioMuted,
  isVideoOff,
  audioOnlyFallback,
  deviceNotice,
  reconnectAttempt,
  diagnostics,
  errorMessage,
  toggleAudio,
  toggleVideo,
  endCall,
  retry,
  startAudioOnly,
  isDoctor,
  otherPartyName,
}: {
  localStream: MediaStream | null;
  remoteStream: MediaStream | null;
  connectionStatus: WebRTCConnectionStatus;
  peerJoined: boolean;
  peerName: string | null;
  isAudioMuted: boolean;
  isVideoOff: boolean;
  audioOnlyFallback: boolean;
  deviceNotice: string | null;
  reconnectAttempt: number;
  diagnostics: WebRTCDiagnostics;
  errorMessage: string | null;
  toggleAudio: () => void;
  toggleVideo: () => void;
  endCall: () => void;
  retry: () => void;
  startAudioOnly: () => void;
  isDoctor: boolean;
  otherPartyName: string;
}) {
  const localVideoRef = useRef<HTMLVideoElement | null>(null);
  const remoteVideoRef = useRef<HTMLVideoElement | null>(null);

  useEffect(() => {
    if (localVideoRef.current && localStream) {
      localVideoRef.current.srcObject = localStream;
    }
  }, [localStream]);

  useEffect(() => {
    if (remoteVideoRef.current && remoteStream) {
      remoteVideoRef.current.srcObject = remoteStream;
    }
  }, [remoteStream]);

  return (
    <div className="overflow-hidden rounded-2xl border border-slate-200 bg-slate-950 shadow-md">
      {/* Top Bar within Viewport */}
      <div className="flex items-center justify-between border-b border-slate-800/80 bg-slate-900/90 px-4 py-2.5 text-xs text-white">
        <div className="flex items-center gap-2">
          <span className="relative flex h-2.5 w-2.5">
            {connectionStatus === "connected" && (
              <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-75" />
            )}
            <span
              className={`relative inline-flex h-2.5 w-2.5 rounded-full ${
                connectionStatus === "connected"
                  ? "bg-emerald-500"
                  : connectionStatus === "connecting" || connectionStatus === "requesting_devices"
                  ? "bg-sky-500"
                  : connectionStatus === "permission_denied" || connectionStatus === "error"
                  ? "bg-red-500"
                  : "bg-amber-500"
              }`}
            />
          </span>
          <span className="font-semibold tracking-wide">
            {connectionStatus === "connected"
              ? "Live WebRTC Consultation"
              : connectionStatus === "reconnecting"
              ? `Reconnecting WebRTC (${reconnectAttempt}/3)…`
              : connectionStatus === "connecting"
              ? "Establishing Media Stream…"
              : connectionStatus === "requesting_devices"
              ? "Requesting Camera & Mic…"
              : connectionStatus === "permission_denied"
              ? "Permissions Denied"
              : connectionStatus === "failed"
              ? "Connection Failed"
              : connectionStatus === "error"
              ? "Media Error"
              : "Room Ready"}
          </span>
        </div>
        <span className="text-slate-400 font-mono text-[11px]">
          {peerJoined ? `${peerName || otherPartyName} (Joined)` : `Waiting for ${isDoctor ? "Patient" : "Doctor"}`}
        </span>
      </div>

      {/* Main Screen Container */}
      <div className="relative aspect-[4/3] sm:aspect-video w-full bg-slate-900 flex items-center justify-center overflow-hidden">
        {/* Remote Video Stream */}
        {remoteStream ? (
          <video
            ref={remoteVideoRef}
            autoPlay
            playsInline
            className="h-full w-full object-cover"
          />
        ) : (
          <div className="flex flex-col items-center justify-center p-6 text-center text-slate-400 space-y-3">
            <div className="flex h-16 w-16 items-center justify-center rounded-full bg-slate-800 text-slate-400 shadow-inner">
              <User aria-hidden className="h-8 w-8" />
            </div>
            <div>
              <p className="font-bold text-white text-base">
                {peerJoined
                  ? `${peerName || otherPartyName} connected`
                  : `Waiting for ${isDoctor ? "patient" : "doctor"} to join…`}
              </p>
              <p className="mt-1 text-xs text-slate-400 max-w-sm">
                {peerJoined
                  ? "Negotiating direct media stream via WebRTC. Video will display momentarily."
                  : "Both participants are authorized for this appointment. Encrypted video establishes automatically upon arrival."}
              </p>
            </div>
            {connectionStatus === "connecting" && (
              <div className="flex items-center gap-2 text-xs text-sky-400 font-medium">
                <RefreshCw aria-hidden className="h-3.5 w-3.5 animate-spin" />
                Negotiating WebRTC tracks…
              </div>
            )}
          </div>
        )}

        {/* Local Picture-in-Picture Video (Bottom-Right) */}
        <div className="absolute bottom-4 right-4 h-24 w-32 sm:h-28 sm:w-40 overflow-hidden rounded-xl border-2 border-white/70 bg-slate-800 shadow-2xl">
          {localStream && !isVideoOff ? (
            <video
              ref={localVideoRef}
              autoPlay
              playsInline
              muted
              className="h-full w-full object-cover -scale-x-100"
            />
          ) : (
            <div className="flex h-full w-full flex-col items-center justify-center bg-slate-900 text-slate-400 text-xs font-medium">
              <VideoOff aria-hidden className="h-5 w-5 text-slate-500 mb-1" />
              Camera Off
            </div>
          )}
          {isAudioMuted && (
            <div className="absolute top-1.5 left-1.5 rounded bg-red-600/90 px-1.5 py-0.5 text-[10px] font-bold text-white flex items-center gap-1 shadow">
              <MicOff aria-hidden className="h-3 w-3" /> Muted
            </div>
          )}
        </div>

        {deviceNotice && !errorMessage && (
          <div className="absolute inset-x-4 top-4 rounded-xl border border-amber-500/50 bg-amber-950/90 p-3 text-xs text-amber-100 backdrop-blur-sm shadow-lg flex items-center gap-2">
            <AlertTriangle aria-hidden className="h-4 w-4 shrink-0 text-amber-400" />
            <span>{deviceNotice}</span>
          </div>
        )}

        {/* Alert / Permission Banner Overlay */}
        {errorMessage && (
          <div className="absolute inset-x-4 top-4 rounded-xl border border-red-500/50 bg-red-950/90 p-4 text-sm text-red-200 backdrop-blur-sm shadow-xl flex items-start gap-3">
            <AlertTriangle aria-hidden className="h-5 w-5 shrink-0 text-red-400 mt-0.5" />
            <div className="flex-1">
              <p className="font-bold text-white">Media &amp; Connection Status</p>
              <p className="mt-1 text-xs text-red-200">{errorMessage}</p>
              <div className="mt-2.5 flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={retry}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-white/20 px-3 py-1.5 text-xs font-semibold text-white hover:bg-white/30 transition-colors shadow-sm"
                >
                  <RefreshCw aria-hidden className="h-3.5 w-3.5" />
                  Retry Connection
                </button>
                {!audioOnlyFallback && (
                  <button
                    type="button"
                    onClick={startAudioOnly}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-sky-600/80 px-3 py-1.5 text-xs font-semibold text-white hover:bg-sky-500 transition-colors shadow-sm"
                  >
                    <Mic aria-hidden className="h-3.5 w-3.5" />
                    Switch to Audio-Only
                  </button>
                )}
              </div>
            </div>
          </div>
        )}
      </div>

      {/* Floating Call Controls Bar */}
      <div className="flex flex-wrap items-center justify-between gap-4 border-t border-slate-800 bg-slate-900 px-5 py-3.5">
        <div className="flex items-center gap-3">
          {/* Audio Mute/Unmute */}
          <button
            type="button"
            onClick={toggleAudio}
            className={`flex h-10 w-10 items-center justify-center rounded-full transition-all shadow-sm ${
              isAudioMuted
                ? "bg-red-600 text-white hover:bg-red-700"
                : "bg-slate-800 text-white hover:bg-slate-700 border border-slate-700"
            }`}
            title={isAudioMuted ? "Unmute Microphone" : "Mute Microphone"}
            aria-label={isAudioMuted ? "Unmute Microphone" : "Mute Microphone"}
          >
            {isAudioMuted ? <MicOff className="h-5 w-5" /> : <Mic className="h-5 w-5" />}
          </button>

          {/* Video On/Off */}
          <button
            type="button"
            onClick={toggleVideo}
            className={`flex h-10 w-10 items-center justify-center rounded-full transition-all shadow-sm ${
              isVideoOff
                ? "bg-red-600 text-white hover:bg-red-700"
                : "bg-slate-800 text-white hover:bg-slate-700 border border-slate-700"
            }`}
            title={isVideoOff ? "Turn On Camera" : "Turn Off Camera"}
            aria-label={isVideoOff ? "Turn On Camera" : "Turn Off Camera"}
          >
            {isVideoOff ? <VideoOff className="h-5 w-5" /> : <Video className="h-5 w-5" />}
          </button>

          {/* Reconnect button */}
          {(connectionStatus === "disconnected" ||
            connectionStatus === "failed" ||
            connectionStatus === "error") && (
            <button
              type="button"
              onClick={retry}
              className="flex items-center gap-1.5 rounded-full bg-sky-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-sky-700 transition-colors shadow-sm"
              title="Reconnect WebRTC call"
            >
              <RefreshCw className="h-3.5 w-3.5" /> Reconnect
            </button>
          )}
          {!audioOnlyFallback && (
            <button
              type="button"
              onClick={startAudioOnly}
              className="flex items-center gap-1.5 rounded-full bg-slate-800 border border-slate-700 px-3.5 py-2 text-xs font-semibold text-slate-200 hover:bg-slate-700 transition-colors"
              title="Switch to Audio-Only Mode"
            >
              Audio Only
            </button>
          )}
        </div>

        {/* End Call / Consultation */}
        <button
          type="button"
          onClick={endCall}
          className="flex items-center gap-2 rounded-full bg-red-600 px-4 py-2 text-xs font-bold uppercase tracking-wider text-white hover:bg-red-700 transition-colors shadow-sm"
        >
          <PhoneOff className="h-4 w-4" />
          End Call
        </button>
      </div>

      {/* WebRTC Connection Diagnostics & Infrastructure Truth Strip */}
      <div className="border-t border-slate-800 bg-slate-950 px-5 py-3 text-[11px] text-slate-300 space-y-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="font-bold text-slate-100 flex items-center gap-1.5">
            <Wifi aria-hidden className="h-3.5 w-3.5 text-sky-400" />
            WebRTC Connection Diagnostics (Estimated)
          </span>
          <div className="flex flex-wrap gap-2">
            <span className="rounded bg-slate-900 border border-slate-800 px-2 py-0.5">
              STUN: {diagnostics.stunStatus}
            </span>
            <span
              className={`rounded border px-2 py-0.5 ${
                diagnostics.turnStatus === "CONNECTED"
                  ? "bg-emerald-950/60 border-emerald-800 text-emerald-300"
                  : "bg-amber-950/60 border-amber-800 text-amber-300"
              }`}
            >
              TURN: {diagnostics.turnStatus}
            </span>
            <span className="rounded bg-slate-900 border border-slate-800 px-2 py-0.5">
              Recording: NOT CONNECTED
            </span>
            <span className="rounded bg-slate-900 border border-slate-800 px-2 py-0.5">
              Transcription: NOT CONNECTED
            </span>
          </div>
        </div>
        <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-2 font-mono text-[10px]">
          <div className="rounded bg-slate-900/70 p-2 border border-slate-800/80">
            <span className="text-slate-400 block">Peer State</span>
            <span className="text-white font-semibold">{diagnostics.connectionState}</span>
          </div>
          <div className="rounded bg-slate-900/70 p-2 border border-slate-800/80">
            <span className="text-slate-400 block">ICE State</span>
            <span className="text-white font-semibold">{diagnostics.iceConnectionState}</span>
          </div>
          <div className="rounded bg-slate-900/70 p-2 border border-slate-800/80">
            <span className="text-slate-400 block">ICE Gather</span>
            <span className="text-white font-semibold">{diagnostics.iceGatheringState}</span>
          </div>
          <div className="rounded bg-slate-900/70 p-2 border border-slate-800/80">
            <span className="text-slate-400 block">Candidate Pair</span>
            <span className="text-white font-semibold">{diagnostics.selectedCandidatePairType}</span>
          </div>
          <div className="rounded bg-slate-900/70 p-2 border border-slate-800/80">
            <span className="text-slate-400 block">RTT</span>
            <span className="text-white font-semibold">
              {diagnostics.roundTripTimeMs != null ? `${diagnostics.roundTripTimeMs} ms` : "Unavailable"}
            </span>
          </div>
          <div className="rounded bg-slate-900/70 p-2 border border-slate-800/80">
            <span className="text-slate-400 block">Jitter / Loss</span>
            <span className="text-white font-semibold">
              {diagnostics.jitterMs != null ? `${diagnostics.jitterMs} ms` : "Unavailable"}
              {diagnostics.packetLossPct != null ? ` / ${diagnostics.packetLossPct}%` : ""}
            </span>
          </div>
          <div className="rounded bg-slate-900/70 p-2 border border-slate-800/80">
            <span className="text-slate-400 block">Est. Bitrate</span>
            <span className="text-white font-semibold">
              {diagnostics.estimatedInboundBitrateKbps != null || diagnostics.estimatedOutboundBitrateKbps != null
                ? `${diagnostics.estimatedInboundBitrateKbps ?? 0}↓ / ${diagnostics.estimatedOutboundBitrateKbps ?? 0}↑ kbps`
                : "Unavailable"}
            </span>
          </div>
        </div>
        <p className="text-[10px] text-slate-400 flex items-center gap-1">
          <Activity aria-hidden className="h-3 w-3" />
          {diagnostics.metricsNote}
        </p>
      </div>
    </div>
  );
}

function ClinicalNotes({
  note,
  onChange,
  isDoctor,
  existing,
  error,
  isLoading,
  isSaving,
  onSave,
}: {
  note: NoteForm;
  onChange: (value: NoteForm) => void;
  isDoctor: boolean;
  existing: TelemedicineClinicalNote | null | undefined;
  error: Error | null;
  isLoading: boolean;
  isSaving: boolean;
  onSave: () => void;
}) {
  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    onSave();
  };

  return (
    <section className="rounded-card border border-slate-200 bg-white p-5 shadow-sm">
      <h2 className="font-bold text-navy-900">Clinical Documentation</h2>
      <p className="mt-1 text-xs text-slate-500">
        {isDoctor
          ? "Clinician-authored notes for this appointment session. Revisions are audited."
          : "Official clinical note recorded by your attending physician."}
      </p>
      {isLoading ? (
        <p role="status" className="mt-4 text-sm text-slate-600">Loading clinical note…</p>
      ) : isDoctor ? (
        <form onSubmit={submit} className="mt-4 space-y-3">
          {NOTE_FIELDS.map(([key, label]) => (
            <label key={key} className="block space-y-1 text-xs font-semibold text-navy-900">
              {label}
              {key === "chiefComplaint" || key === "followUp" ? (
                <Input
                  value={note[key]}
                  maxLength={2000}
                  onChange={(event) => onChange({ ...note, [key]: event.target.value })}
                />
              ) : (
                <textarea
                  value={note[key]}
                  maxLength={10000}
                  rows={key === "assessment" || key === "plan" ? 3 : 2}
                  onChange={(event) => onChange({ ...note, [key]: event.target.value })}
                  className="w-full rounded-control border border-mist-200 bg-white px-3 py-2 text-sm text-navy-900 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-medical-600"
                />
              )}
            </label>
          ))}
          {error && <p role="alert" className="text-sm text-red-700">{error.message}</p>}
          <Button type="submit" isLoading={isSaving} size="sm">Save Note</Button>
          {existing && <p role="status" className="text-xs text-slate-500">Last saved {formatTime(existing.updatedAt)}</p>}
        </form>
      ) : existing ? (
        <dl className="mt-4 space-y-3">
          {NOTE_FIELDS.filter(([key]) => existing[key]).map(([key, label]) => (
            <div key={key}>
              <dt className="text-xs font-bold uppercase tracking-wide text-slate-500">{label}</dt>
              <dd className="mt-1 whitespace-pre-wrap text-sm text-navy-900">{existing[key]}</dd>
            </div>
          ))}
          <p className="text-xs text-slate-500">Last updated {formatTime(existing.updatedAt)}</p>
        </dl>
      ) : (
        <p className="mt-4 text-sm text-slate-600">No clinician note recorded yet for this session.</p>
      )}
    </section>
  );
}

function Chat({ conversationId }: { conversationId: string }) {
  const queryClient = useQueryClient();
  const [body, setBody] = useState("");
  const [pendingKey, setPendingKey] = useState<string | null>(null);
  const [olderMessages, setOlderMessages] = useState<
    Awaited<ReturnType<typeof telemedicineService.messages>>["items"]
  >([]);
  const [olderCursor, setOlderCursor] = useState<string | null>(null);
  const [hasMoreOlder, setHasMoreOlder] = useState(false);
  const messages = useQuery({
    queryKey: ["telemedicine-messages", conversationId],
    queryFn: () => telemedicineService.messages(conversationId),
    refetchInterval: 5_000,
  });
  const allMessages = [...olderMessages, ...(messages.data?.items ?? [])];
  const newestId = messages.data?.items.at(-1)?.id;
  const markRead = useMutation({ mutationFn: () => telemedicineService.markRead(conversationId) });
  const markReadMessages = markRead.mutate;
  useEffect(() => {
    if (newestId) markReadMessages();
  }, [markReadMessages, newestId]);
  const loadOlder = useMutation({
    mutationFn: (cursor: string) => telemedicineService.messages(conversationId, cursor),
    onSuccess: (page) => {
      setOlderMessages((current) => [...page.items, ...current]);
      setOlderCursor(page.nextBefore);
      setHasMoreOlder(page.hasMore);
    },
  });
  const send = useMutation({
    mutationFn: ({ text, id }: { text: string; id: string }) =>
      telemedicineService.sendMessage(conversationId, text, id),
    onSuccess: async () => {
      setBody("");
      setPendingKey(null);
      await queryClient.invalidateQueries({ queryKey: ["telemedicine-messages", conversationId] });
      await queryClient.invalidateQueries({ queryKey: ["telemedicine-conversations"] });
    },
  });
  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const text = body.trim();
    if (!text || send.isPending) return;
    const id = pendingKey ?? crypto.randomUUID();
    setPendingKey(id);
    send.mutate({ text, id });
  };

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between gap-3">
        <p className="text-xs text-slate-500">Live conversation polling active</p>
        <span className="inline-flex items-center gap-1 text-xs text-slate-400">
          <Paperclip aria-hidden className="h-3.5 w-3.5" /> Text only
        </span>
      </div>
      {messages.isLoading ? (
        <p role="status" className="rounded-lg bg-slate-50 p-4 text-sm text-slate-600">Loading messages…</p>
      ) : messages.error ? (
        <ErrorState title="Messages could not be loaded" body={messages.error.message} onRetry={() => void messages.refetch()} />
      ) : allMessages.length === 0 ? (
        <EmptyState title="No messages yet" body="Messages exchanged here are visible exclusively to the patient and assigned doctor." />
      ) : (
        <>
          {(olderCursor ? hasMoreOlder : messages.data?.hasMore) && (
            <Button
              type="button"
              variant="secondary"
              size="sm"
              isLoading={loadOlder.isPending}
              onClick={() => {
                const cursor = olderCursor ?? messages.data?.nextBefore;
                if (cursor) loadOlder.mutate(cursor);
              }}
            >
              Load older messages
            </Button>
          )}
          <ol aria-label="Conversation messages" className="max-h-[22rem] space-y-3 overflow-y-auto rounded-xl bg-slate-50 p-3">
            {allMessages.map((item) => (
              <li key={item.id} className="rounded-lg border border-slate-200 bg-white p-3 shadow-xs">
                <p className="whitespace-pre-wrap break-words text-sm text-navy-900">{item.body}</p>
                <div className="mt-2 flex flex-wrap justify-between gap-2 text-[11px] text-slate-500">
                  <time dateTime={item.createdAt}>{formatTime(item.createdAt)}</time>
                  {item.readByRecipient && <span className="font-medium text-emerald-600">Read</span>}
                </div>
              </li>
            ))}
          </ol>
        </>
      )}
      {loadOlder.error && (
        <p role="alert" className="text-sm text-red-700">
          {loadOlder.error.message}
        </p>
      )}
      {send.error && (
        <p role="alert" className="rounded-lg bg-red-50 p-3 text-sm text-red-800">
          {send.error.message} Your retry will keep the same message identifier to avoid duplicates.
        </p>
      )}
      <form onSubmit={submit} className="space-y-2 border-t border-slate-100 pt-3">
        <label htmlFor="secure-message" className="text-xs font-semibold text-navy-900">Message</label>
        <textarea
          id="secure-message"
          value={body}
          maxLength={4000}
          onChange={(event) => setBody(event.target.value)}
          placeholder="Send a secure message to participant…"
          rows={3}
          className="w-full rounded-control border border-mist-200 bg-white px-3 py-2 text-sm text-navy-900 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-medical-600"
        />
        <div className="flex items-center justify-between gap-3">
          <span className="text-[11px] text-slate-400">{body.length}/4000</span>
          <Button type="submit" size="sm" isLoading={send.isPending} disabled={!body.trim()}>
            <Send aria-hidden className="h-3.5 w-3.5" /> Send
          </Button>
        </div>
      </form>
    </div>
  );
}

function noteFromData(data: TelemedicineClinicalNote): NoteForm {
  return {
    chiefComplaint: data.chiefComplaint ?? "",
    symptoms: data.symptoms ?? "",
    observations: data.observations ?? "",
    assessment: data.assessment ?? "",
    plan: data.plan ?? "",
    followUp: data.followUp ?? "",
  };
}
