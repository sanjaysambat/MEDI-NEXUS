"use client";

import { useEffect, useState } from "react";
import {
  medicalAIService,
  type MedicalOCRData,
  type PendingMedicalReview,
} from "@/services/medical-ai.service";

function errorMessage(error: unknown, fallback: string) {
  return error instanceof Error ? error.message : fallback;
}

export function DoctorMedicalReview() {
  const [items, setItems] = useState<PendingMedicalReview[]>([]);
  const [selected, setSelected] = useState<PendingMedicalReview | null>(null);
  const [ocr, setOcr] = useState<MedicalOCRData | null>(null);
  const [notes, setNotes] = useState("");
  const [modifications, setModifications] = useState("{}");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  async function refresh() {
    setItems(await medicalAIService.pendingReviews());
  }

  useEffect(() => {
    let active = true;
    void medicalAIService.pendingReviews()
      .then((pending) => { if (active) setItems(pending); })
      .catch((cause) => { if (active) setError(errorMessage(cause, "Could not load the review queue.")); });
    return () => { active = false; };
  }, []);

  async function selectItem(item: PendingMedicalReview) {
    setSelected(item);
    setOcr(null);
    setError("");
    setMessage("");
    try {
      setOcr(await medicalAIService.ocr(item.documentId));
    } catch (cause) {
      setError(errorMessage(cause, "Could not load document extraction."));
    }
  }

  async function downloadOriginal() {
    if (!selected) return;
    try {
      const blob = await medicalAIService.download(selected.documentId);
      const url = URL.createObjectURL(blob);
      const anchor = window.document.createElement("a");
      anchor.href = url;
      anchor.download = selected.fileName;
      anchor.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (cause) {
      setError(errorMessage(cause, "The original file could not be downloaded."));
    }
  }

  async function submitReview(decision: "ACCEPTED" | "REJECTED" | "MODIFIED") {
    if (!selected) return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      let parsedModifications: Record<string, unknown> = {};
      if (decision === "MODIFIED") {
        const value: unknown = JSON.parse(modifications);
        if (!value || typeof value !== "object" || Array.isArray(value)) {
          throw new Error("Modifications must be a JSON object.");
        }
        parsedModifications = value as Record<string, unknown>;
      }
      await medicalAIService.review(selected.id, {
        decision,
        notes: notes.trim() || undefined,
        modifications: parsedModifications,
      });
      setMessage("Review recorded. Existing lab, prescription, and medical-record data were not changed.");
      setSelected(null);
      setOcr(null);
      await refresh();
    } catch (cause) {
      setError(errorMessage(cause, "The review could not be recorded."));
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="mx-auto max-w-6xl space-y-6 p-4 md:p-8">
      <header className="dashboard-card space-y-2">
        <p className="text-sm font-semibold uppercase tracking-wide text-medical-600">Clinician review</p>
        <h1 className="text-3xl font-bold text-navy-900">Medical document review</h1>
        <p className="max-w-3xl text-sm text-slate-600">
          Review extracted content against the original file. Acceptance records your review of this extraction only;
          it does not create a diagnosis, prescription, verified lab result, or change an existing patient record.
        </p>
      </header>
      {(error || message) && (
        <p role={error ? "alert" : "status"} className={error ? "rounded-xl bg-red-50 p-3 text-sm text-red-800" : "rounded-xl bg-emerald-50 p-3 text-sm text-emerald-800"}>
          {error || message}
        </p>
      )}
      <section className="grid gap-4 lg:grid-cols-[minmax(250px,0.7fr)_minmax(0,1.5fr)]">
        <div className="dashboard-card space-y-3">
          <h2 className="text-lg font-semibold">Pending reviews ({items.length})</h2>
          {items.length === 0 && <p className="text-sm text-slate-600">No authorized documents are awaiting review.</p>}
          {items.map((item) => (
            <button
              key={item.id}
              className={`block w-full rounded-xl p-3 text-left ring-1 ${selected?.id === item.id ? "bg-medical-50 ring-medical-400" : "bg-slate-50 ring-slate-200"}`}
              type="button"
              onClick={() => void selectItem(item)}
            >
              <span className="block break-words font-semibold">{item.fileName}</span>
              <span className="text-xs text-slate-500">{item.classification.replaceAll("_", " ")} · {new Date(item.createdAt).toLocaleDateString()}</span>
            </button>
          ))}
        </div>

        {selected && (
          <section className="dashboard-card space-y-4" aria-labelledby="review-document">
            <div>
              <h2 id="review-document" className="break-words text-xl font-semibold">{selected.fileName}</h2>
              <p className="text-sm text-slate-600">Classification: {selected.classification.replaceAll("_", " ")}</p>
            </div>
            <p className="rounded-xl bg-amber-50 p-3 text-sm text-amber-900">
              Confirm patient identity and compare all extracted values with the original document. OCR confidence is not clinical validity.
            </p>
            <button className="btn-ghost" type="button" onClick={() => void downloadOriginal()}>
              Download original document
            </button>
            {ocr ? (
              <>
                <div>
                  <h3 className="font-semibold">Extracted fields</h3>
                  <ul className="mt-2 space-y-2 text-sm">
                    {ocr.entities.map((entity) => (
                      <li key={entity.id} className="rounded-xl bg-slate-50 p-3">
                        <strong>{entity.entityType.replaceAll("_", " ")}</strong>: {entity.value} {entity.unit ?? ""}
                        <div className="text-xs text-slate-500">
                          Page {entity.sourcePage ?? "unknown"} · {entity.confidence == null ? "Confidence unavailable" : `${Math.round(entity.confidence * 100)}% confidence`}
                        </div>
                        <blockquote className="mt-1 border-l-2 border-slate-300 pl-2 text-slate-600">{entity.sourceExcerpt}</blockquote>
                      </li>
                    ))}
                    {ocr.entities.length === 0 && <li>No structured fields were extracted.</li>}
                  </ul>
                </div>
                <div>
                  <h3 className="font-semibold">Extracted text</h3>
                  <pre className="mt-2 max-h-72 overflow-auto whitespace-pre-wrap rounded-xl bg-slate-50 p-3 text-xs">{ocr.extractedText}</pre>
                </div>
                <label className="block space-y-1 text-sm">
                  <span>Review notes (optional)</span>
                  <textarea className="input-field min-h-20" value={notes} onChange={(event) => setNotes(event.target.value)} maxLength={2000} />
                </label>
                <label className="block space-y-1 text-sm">
                  <span>Modifications as JSON (required only for “Record modifications”)</span>
                  <textarea className="input-field min-h-24 font-mono text-xs" value={modifications} onChange={(event) => setModifications(event.target.value)} />
                </label>
                <div className="flex flex-wrap gap-2">
                  <button className="btn-primary" disabled={busy} onClick={() => void submitReview("ACCEPTED")} type="button">Accept extraction</button>
                  <button className="btn-ghost" disabled={busy} onClick={() => void submitReview("MODIFIED")} type="button">Record modifications</button>
                  <button className="btn-ghost" disabled={busy} onClick={() => void submitReview("REJECTED")} type="button">Reject extraction</button>
                </div>
              </>
            ) : <p className="text-sm text-slate-600">Loading extraction data...</p>}
          </section>
        )}
      </section>
    </main>
  );
}
