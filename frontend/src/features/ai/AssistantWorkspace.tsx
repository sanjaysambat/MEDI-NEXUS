"use client";

import { useEffect, useMemo, useState } from "react";
import { appointmentService } from "@/services/appointment.service";
import { aiService, type AIConversation, type AIMessage, type AIProviderStatus, type AssistantMode } from "@/services/ai.service";
import type { Appointment } from "@/types";
import { AiDisclaimer } from "@/components/ai/AiDisclaimer";

type Role = "PATIENT" | "DOCTOR";

const patientModes: { value: AssistantMode; label: string }[] = [
  { value: "GENERAL", label: "General health information" },
  { value: "PATIENT_RECORD", label: "My medical records" },
  { value: "LAB_REPORT", label: "My lab reports" },
  { value: "MEDICATION_INFORMATION", label: "Medication information" },
];

export function AssistantWorkspace({ role }: { role: Role }) {
  const [status, setStatus] = useState<AIProviderStatus | null>(null);
  const [conversations, setConversations] = useState<AIConversation[]>([]);
  const [appointments, setAppointments] = useState<Appointment[]>([]);
  const [consent, setConsent] = useState(false);
  const [consentSaved, setConsentSaved] = useState(false);
  const [mode, setMode] = useState<AssistantMode>("GENERAL");
  const [appointmentId, setAppointmentId] = useState("");
  const [selectedId, setSelectedId] = useState("");
  const [messages, setMessages] = useState<AIMessage[]>([]);
  const [draft, setDraft] = useState("");
  const [loading, setLoading] = useState(true);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");

  const modes = role === "PATIENT"
    ? patientModes
    : [
        { value: "GENERAL" as const, label: "General health information" },
        { value: "DOCTOR_CLINICAL_DRAFT" as const, label: "Clinical note draft" },
      ];
  const selected = useMemo(
    () => conversations.find((conversation) => conversation.id === selectedId),
    [conversations, selectedId],
  );

  useEffect(() => {
    let mounted = true;
    async function load() {
      setLoading(true);
      const [statusResult, conversationsResult] = await Promise.allSettled([
        aiService.status(),
        aiService.conversations(),
      ]);
      if (!mounted) return;
      if (statusResult.status === "fulfilled") setStatus(statusResult.value);
      else setError("Assistant service status is unavailable.");
      if (conversationsResult.status === "fulfilled") {
        setConversations(conversationsResult.value);
        setSelectedId(conversationsResult.value[0]?.id ?? "");
      } else {
        setError("Could not load your assistant conversations.");
      }
      if (role === "PATIENT") {
        try {
          const consentResult = await aiService.contextConsent();
          if (mounted) setConsent(consentResult.granted);
        } catch {
          if (mounted) setError("Could not load the patient-context consent setting.");
        }
      }
      if (role === "DOCTOR") {
        try {
          const appointmentResult = await appointmentService.list();
          if (mounted) setAppointments(appointmentResult);
        } catch {
          if (mounted) setError("Could not load appointments for clinical-draft access.");
        }
      }
      if (mounted) setLoading(false);
    }
    void load();
    return () => { mounted = false; };
  }, [role]);

  useEffect(() => {
    let mounted = true;
    if (!selectedId) {
      setMessages([]);
      return;
    }
    void aiService.messages(selectedId)
      .then((items) => { if (mounted) setMessages(items); })
      .catch(() => { if (mounted) setError("Could not load messages for this conversation."); });
    return () => { mounted = false; };
  }, [selectedId]);

  async function createConversation() {
    setError("");
    try {
      const conversation = await aiService.createConversation({
        mode,
        ...(role === "DOCTOR" && mode === "DOCTOR_CLINICAL_DRAFT"
          ? { appointmentId }
          : {}),
      });
      setConversations((items) => [conversation, ...items]);
      setSelectedId(conversation.id);
      setMessages([]);
    } catch (cause) {
      setError(errorText(cause, "Could not create a conversation."));
    }
  }

  async function sendMessage(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const content = draft.trim();
    if (!selectedId || !content || sending) return;
    setSending(true);
    setError("");
    try {
      await aiService.send(selectedId, content);
      setMessages(await aiService.messages(selectedId));
      setConversations(await aiService.conversations());
      setDraft("");
    } catch (cause) {
      setError(errorText(cause, "The assistant could not complete that request."));
    } finally {
      setSending(false);
    }
  }

  async function updateConsent(next: boolean) {
    setError("");
    try {
      await aiService.setContextConsent(next);
      setConsent(next);
      setConsentSaved(true);
    } catch (cause) {
      setError(errorText(cause, "Could not update your consent setting."));
    }
  }

  async function archiveConversation() {
    if (!selectedId) return;
    try {
      await aiService.archive(selectedId);
      setConversations(await aiService.conversations());
      setSelectedId("");
      setMessages([]);
    } catch (cause) {
      setError(errorText(cause, "Could not archive this conversation."));
    }
  }

  async function deleteConversation() {
    if (!selectedId) return;
    try {
      await aiService.remove(selectedId);
      const remaining = await aiService.conversations();
      setConversations(remaining);
      setSelectedId(remaining[0]?.id ?? "");
    } catch (cause) {
      setError(errorText(cause, "Could not delete this conversation."));
    }
  }

  return (
    <main className="mx-auto max-w-7xl space-y-6 px-4 py-8 sm:px-6">
      <header>
        <p className="text-sm font-semibold uppercase tracking-wide text-brand-700">MediNexus AI</p>
        <h1 className="mt-1 text-3xl font-bold text-navy-950">Medical information assistant</h1>
        <p className="mt-2 max-w-3xl text-sm text-mist-700">
          Ask about general health information or, with your control and authorization, selected records.
          The assistant does not diagnose or prescribe.
        </p>
      </header>

      {status && (
        <section className="surface grid gap-3 p-4 sm:grid-cols-4" aria-label="Local AI runtime diagnostics">
          <div>
            <p className="text-xs font-semibold uppercase text-mist-600">Local AI Runtime</p>
            <p className="mt-1 text-sm font-semibold text-navy-950">
              {status.reachable && (status.available ?? status.chatModelAvailable ?? true)
                ? `Online (${status.provider})`
                : status.reachable
                  ? "Model Unavailable"
                  : "Offline / Unreachable"}
            </p>
          </div>
          <div>
            <p className="text-xs font-semibold uppercase text-mist-600">Selected Chat Model</p>
            <p className="mt-1 text-sm text-navy-950">{status.selectedModel || status.model || "Not configured"}</p>
          </div>
          <div>
            <p className="text-xs font-semibold uppercase text-mist-600">Embedding &amp; Vector Store</p>
            <p className="mt-1 text-sm text-navy-950">
              {status.embeddingModel || "None"} ({status.embeddingReady ? "Ready" : "Unavailable"})
            </p>
          </div>
          <div>
            <p className="text-xs font-semibold uppercase text-mist-600">RAG Knowledge Base</p>
            <p className="mt-1 text-sm text-navy-950">
              {status.retrievalReady
                ? `Ready · ${status.verifiedKnowledgeDocuments} verified docs`
                : `${status.knowledgeRetrievalStatus || "not_ready"} · ${status.verifiedKnowledgeDocuments} docs`}
            </p>
          </div>
        </section>
      )}

      {status && (!status.reachable || status.available === false) && (
        <div role="status" className="rounded-xl border border-amber-300 bg-amber-50 p-4 text-sm text-amber-950">
          {status.statusDetail ||
            "Local AI is not configured or reachable. Generated medical answers are disabled; no mock answer will be shown."}{" "}
          Emergency and medication-safety guidance remains active.
        </div>
      )}
      {role === "PATIENT" && (
        <section className="surface flex flex-col gap-3 p-4 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="font-semibold">Use my records for assistant context</h2>
            <p className="mt-1 max-w-2xl text-sm text-mist-700">
              When enabled, only your records relevant to the selected mode may be used by your configured
              local model. This does not enable access for other users.
            </p>
          </div>
          <label className="flex items-center gap-2 text-sm font-medium">
            <input
              type="checkbox"
              checked={consent}
              onChange={(event) => { void updateConsent(event.target.checked); }}
              className="h-4 w-4 accent-brand-700"
            />
            Allow this use
          </label>
          {consentSaved && <span className="text-xs text-emerald-800">Preference saved</span>}
        </section>
      )}

      <div className="grid min-h-[640px] gap-5 lg:grid-cols-[280px_minmax(0,1fr)]">
        <aside className="surface flex flex-col gap-4 p-4">
          <div>
            <label htmlFor="assistant-mode" className="mb-1 block text-xs font-semibold uppercase text-mist-600">New conversation mode</label>
            <select
              id="assistant-mode"
              value={mode}
              onChange={(event) => setMode(event.target.value as AssistantMode)}
              className="w-full rounded-control border border-mist-200 bg-white px-3 py-2 text-sm"
            >
              {modes.map((item) => <option key={item.value} value={item.value}>{item.label}</option>)}
            </select>
          </div>
          {role === "DOCTOR" && mode === "DOCTOR_CLINICAL_DRAFT" && (
            <div>
              <label htmlFor="assistant-appointment" className="mb-1 block text-xs font-semibold uppercase text-mist-600">Authorized appointment</label>
              <select
                id="assistant-appointment"
                value={appointmentId}
                onChange={(event) => setAppointmentId(event.target.value)}
                className="w-full rounded-control border border-mist-200 bg-white px-3 py-2 text-sm"
              >
                <option value="">Choose an appointment</option>
                {appointments.map((appointment) => (
                  <option key={appointment.id} value={appointment.id}>
                    {appointment.date} · {appointment.time} · {appointment.doctorName}
                  </option>
                ))}
              </select>
              <p className="mt-1 text-xs text-mist-600">Patient context is available only when the patient has granted AI context consent.</p>
            </div>
          )}
          <button
            type="button"
            onClick={() => { void createConversation(); }}
            disabled={role === "DOCTOR" && mode === "DOCTOR_CLINICAL_DRAFT" && !appointmentId}
            className="rounded-control bg-brand-700 px-3 py-2 text-sm font-semibold text-white hover:bg-brand-800 disabled:opacity-50"
          >
            Start conversation
          </button>
          <div className="border-t border-mist-200 pt-3">
            <h2 className="mb-2 text-xs font-semibold uppercase tracking-wide text-mist-600">Recent conversations</h2>
            {loading ? <p className="text-sm text-mist-600">Loading…</p> : conversations.length === 0 ? (
              <p className="text-sm text-mist-600">No conversations yet.</p>
            ) : (
              <ul className="space-y-1">
                {conversations.filter((item) => item.status === "active").map((item) => (
                  <li key={item.id}>
                    <button
                      type="button"
                      onClick={() => setSelectedId(item.id)}
                      className={`w-full rounded-lg px-3 py-2 text-left text-sm ${selectedId === item.id ? "bg-brand-50 font-semibold text-brand-900" : "hover:bg-mist-50"}`}
                    >
                      <span className="block truncate">{item.topic || item.mode}</span>
                      <span className="mt-0.5 block text-xs font-normal text-mist-600">{modeLabel(item.mode)}</span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </aside>

        <section className="surface flex min-h-[640px] flex-col overflow-hidden">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-mist-200 px-5 py-4">
            <div>
              <h2 className="font-semibold">{selected?.topic || "Your assistant conversation"}</h2>
              <p className="text-xs text-mist-600">{selected ? modeLabel(selected.mode) : "Create a conversation to begin"}</p>
            </div>
            {selected && (
              <div className="flex gap-2">
                <button type="button" onClick={() => { void archiveConversation(); }} className="rounded-control border border-mist-300 px-3 py-1.5 text-xs hover:bg-mist-50">Archive</button>
                <button type="button" onClick={() => { void deleteConversation(); }} className="rounded-control border border-red-200 px-3 py-1.5 text-xs text-red-800 hover:bg-red-50">Delete</button>
              </div>
            )}
          </div>
          <div className="flex-1 space-y-5 overflow-y-auto p-5" role="log" aria-live="polite" aria-label="Assistant messages">
            {messages.map((message) => (
              <article key={message.id} className={message.sender === "user" ? "ml-auto max-w-3xl" : "mr-auto max-w-3xl"}>
                <p className="mb-1 text-xs font-semibold uppercase tracking-wide text-mist-600">
                  {message.sender === "user"
                    ? "You"
                    : message.messageMetadata?.safetyTriggered
                      ? "Clinical safety alert"
                      : (message.messageMetadata?.clinicalReviewRequired || message.messageMetadata?.requiresClinicianReview)
                        ? "AI-generated draft · clinician review required"
                        : `MediNexus AI${message.messageMetadata?.model ? ` · ${message.messageMetadata.model}` : ""}`}
                </p>
                <div
                  className={`whitespace-pre-wrap rounded-2xl px-4 py-3 text-sm leading-6 ${
                    message.sender === "user"
                      ? "bg-brand-700 text-white"
                      : message.messageMetadata?.requiresEscalation
                        ? "border border-red-300 bg-red-50 text-red-950"
                        : "bg-mist-100 text-navy-950"
                  }`}
                >
                  {message.content}
                </div>
                {message.sender === "assistant" &&
                  (message.messageMetadata?.insufficientEvidence ||
                    message.messageMetadata?.groundingStatus === "no_relevant_context") && (
                    <p className="mt-2 rounded-lg border border-amber-200 bg-amber-50 px-3 py-1.5 text-xs text-amber-950">
                      No matching verified knowledge sources or clinical records were retrieved for this query.
                    </p>
                  )}
                {message.messageMetadata?.citations && message.messageMetadata.citations.length > 0 && (
                  <div className="mt-2 space-y-1 text-xs text-mist-700">
                    <p className="font-semibold">Sources and records used</p>
                    {message.messageMetadata.citations.map((citation, index) => (
                      <div key={`${citation.sourceId ?? citation.sourceUrl ?? citation.label ?? citation.title}-${index}`}>
                        <p>
                          [{index + 1}] {citation.sourceUrl ? (
                            <a href={citation.sourceUrl} target="_blank" rel="noreferrer" className="underline">
                              {citation.label || citation.title || "Clinical source"}
                            </a>
                          ) : (citation.label || citation.title || "Clinical source")}
                          {citation.publisher ? ` · ${citation.publisher}` : ""}
                          {citation.sourceType ? ` · ${citation.sourceType}` : ""}
                          {citation.date ? ` · ${citation.date}` : ""}
                        </p>
                        {(citation.passageSnippet || citation.snippet) && (
                          <p className="mt-0.5 line-clamp-2 text-[11px] text-mist-600">
                            {citation.passageSnippet || citation.snippet}
                          </p>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </article>
            ))}
            {!selected && <p className="m-auto max-w-md text-center text-sm text-mist-600">Choose a mode and start a conversation. Your chats are private to your account.</p>}
          </div>
          {error && <p role="alert" className="mx-5 mb-3 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-800">{error}</p>}
          <form onSubmit={(event) => { void sendMessage(event); }} className="flex items-end gap-2 border-t border-mist-200 p-4">
            <textarea
              aria-label="Message the medical information assistant"
              value={draft}
              onChange={(event) => setDraft(event.target.value)}
              maxLength={4000}
              rows={2}
              disabled={!selected || sending}
              placeholder={selected ? "Ask a question. Do not use for emergencies." : "Start a conversation to ask a question"}
              className="min-h-12 flex-1 resize-y rounded-control border border-mist-300 px-3 py-2 text-sm disabled:bg-mist-50"
            />
            <button
              type="submit"
              disabled={!selected || !draft.trim() || sending}
              className="rounded-control bg-brand-700 px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-50"
            >
              {sending ? "Working…" : "Send"}
            </button>
          </form>
          <div className="px-4 pb-4"><AiDisclaimer /></div>
        </section>
      </div>
    </main>
  );
}

function modeLabel(mode: AssistantMode) {
  return [...patientModes, { value: "DOCTOR_CLINICAL_DRAFT" as const, label: "Clinical note draft" }]
    .find((item) => item.value === mode)?.label ?? "General health information";
}

function errorText(error: unknown, fallback: string) {
  return error instanceof Error ? error.message : fallback;
}
