"use client";

import { useCallback, useEffect, useState } from "react";
import { aiService } from "@/services/ai.service";
import {
  medicalAIService,
  type MedicalAIResult,
  type MedicalAIStatus,
  type MedicalDocument,
  type MedicalOCRData,
  type MedicalReportInsight,
} from "@/services/medical-ai.service";

function errorMessage(error: unknown, fallback: string) {
  return error instanceof Error ? error.message : fallback;
}

export function PatientMedicalDocuments() {
  const [documents, setDocuments] = useState<MedicalDocument[]>([]);
  const [status, setStatus] = useState<MedicalAIStatus | null>(null);
  const [consent, setConsent] = useState(false);
  const [selected, setSelected] = useState<{
    result: MedicalAIResult;
    ocr: MedicalOCRData;
  } | null>(null);
  const [insight, setInsight] = useState<MedicalReportInsight | null>(null);
  const [chatQuestion, setChatQuestion] = useState("");
  const [chatAnswer, setChatAnswer] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  const refresh = useCallback(async () => {
    setDocuments(await medicalAIService.documents());
  }, []);

  useEffect(() => {
    let active = true;
    void Promise.allSettled([
      medicalAIService.documents(),
      medicalAIService.status(),
      aiService.contextConsent(),
    ]).then(([docs, providerStatus, contextConsent]) => {
      if (!active) return;
      if (docs.status === "fulfilled") setDocuments(docs.value);
      else setError("Could not load your private documents.");
      if (providerStatus.status === "fulfilled") setStatus(providerStatus.value);
      else setError("Document processing status is unavailable.");
      if (contextConsent.status === "fulfilled") setConsent(contextConsent.value.granted);
      else setError("Could not load your AI context consent setting.");
    });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (!documents.some((document) =>
      document.latestJob?.status === "QUEUED" ||
      document.latestJob?.status === "PROCESSING",
    )) return;
    const timer = window.setInterval(() => {
      void refresh().catch(() => setError("Could not refresh document processing status."));
    }, 3000);
    return () => window.clearInterval(timer);
  }, [documents, refresh]);

  async function upload(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const file = new FormData(form).get("document");
    if (!(file instanceof File) || file.size === 0) {
      setError("Choose a document before uploading.");
      return;
    }
    setBusy(true);
    setError("");
    setMessage("");
    try {
      await medicalAIService.upload(file);
      form.reset();
      await refresh();
      setMessage("The original file is encrypted and saved in your private vault.");
    } catch (cause) {
      setError(errorMessage(cause, "The document could not be uploaded."));
    } finally {
      setBusy(false);
    }
  }

  async function updateConsent(next: boolean) {
    setError("");
    try {
      await aiService.setContextConsent(next);
      setConsent(next);
      setMessage(next
        ? "AI document processing consent was enabled."
        : "AI document processing consent was withdrawn.");
    } catch (cause) {
      setError(errorMessage(cause, "The consent setting could not be updated."));
    }
  }

  async function process(document: MedicalDocument, imageAnalysis = false) {
    setBusy(true);
    setError("");
    setMessage("");
    try {
      if (!consent) throw new Error("Enable AI context consent before requesting analysis.");
      if (imageAnalysis) await medicalAIService.analyzeImage(document.id);
      else await medicalAIService.process(document.id);
      await refresh();
      setMessage(imageAnalysis
        ? "Image analysis was queued. The worker will report if a validated local model is unavailable."
        : "Text extraction was queued for the local processing worker.");
    } catch (cause) {
      setError(errorMessage(cause, "The processing request could not be queued."));
    } finally {
      setBusy(false);
    }
  }

  async function showResults(documentId: string) {
    setError("");
    setChatAnswer("");
    setChatQuestion("");
    try {
      const [result, ocr, intelligence] = await Promise.all([
        medicalAIService.result(documentId),
        medicalAIService.ocr(documentId),
        medicalAIService.intelligence(documentId).catch(() => null),
      ]);
      setSelected({ result, ocr });
      setInsight(intelligence);
    } catch (cause) {
      setError(errorMessage(cause, "The document results are not available yet."));
    }
  }

  async function askIntelligenceQuestion(documentId: string) {
    const trimmed = chatQuestion.trim();
    if (!trimmed) return;
    setError("");
    try {
      const answer = await medicalAIService.chat(documentId, trimmed);
      setChatAnswer(answer.answer);
      setChatQuestion("");
    } catch (cause) {
      setError(errorMessage(cause, "The report chatbot could not answer that question."));
    }
  }

  async function download(document: MedicalDocument) {
    setError("");
    try {
      const blob = await medicalAIService.download(document.id);
      const url = URL.createObjectURL(blob);
      const anchor = window.document.createElement("a");
      anchor.href = url;
      anchor.download = document.fileName;
      anchor.click();
      URL.revokeObjectURL(url);
    } catch (cause) {
      setError(errorMessage(cause, "The original file could not be downloaded."));
    }
  }

  return (
    <main className="mx-auto max-w-5xl space-y-6 p-4 md:p-8">
      <header className="dashboard-card space-y-2">
        <p className="text-sm font-semibold uppercase tracking-wide text-medical-600">Private medical documents</p>
        <h1 className="text-3xl font-bold text-navy-900">Reports &amp; imaging</h1>
        <p className="max-w-3xl text-sm text-slate-600">
          Upload your original reports to your encrypted private vault. Text extraction is a local, queued workflow;
          extracted fields are unverified until a clinician reviews them.
        </p>
      </header>

      <section className="dashboard-card space-y-3" aria-labelledby="readiness-heading">
        <h2 id="readiness-heading" className="text-lg font-semibold">Processing readiness</h2>
        <ul className="grid gap-2 text-sm md:grid-cols-3">
          <li>Encrypted storage: {status?.encryptedStorageReady ? "Ready" : "Not configured"}</li>
          <li>OCR engine: {status?.ocrEngineConfigured ? "Configured" : "Unavailable"}</li>
          <li>Validated imaging model: {status?.imagingModelConfigured ? "Configured" : "Unavailable"}</li>
        </ul>
        {!status?.encryptedStorageReady && (
          <p className="text-sm text-amber-800">Secure upload is disabled until encryption storage is configured.</p>
        )}
        {!status?.ocrEngineConfigured && (
          <p className="text-sm text-amber-800">
            Scanned pages cannot be OCR-processed until a local OCR engine is installed. Text-based PDFs may still be readable.
          </p>
        )}
        {!status?.imagingModelConfigured && (
          <p className="text-sm text-slate-600">
            Imaging inference is disabled. Uploads remain available, but no diagnostic image analysis will be generated.
          </p>
        )}
      </section>

      <section className="dashboard-card space-y-4">
        <h2 className="text-lg font-semibold">Upload a document</h2>
        <form onSubmit={upload} className="flex flex-col gap-3 sm:flex-row">
          <input
            className="input-field"
            type="file"
            name="document"
            accept=".pdf,.png,.jpg,.jpeg,.tif,.tiff,.txt"
            aria-label="Select medical document"
            disabled={!status?.encryptedStorageReady || busy}
          />
          <button className="btn-primary shrink-0" type="submit" disabled={!status?.encryptedStorageReady || busy}>
            {busy ? "Working..." : "Upload securely"}
          </button>
        </form>
        <p className="text-xs text-slate-500">PDF, PNG, JPEG, TIFF, or UTF-8 text; maximum 10 MB. Unsupported files are rejected.</p>
        <label className="flex items-start gap-3 text-sm text-slate-700">
          <input
            type="checkbox"
            checked={consent}
            onChange={(event) => void updateConsent(event.target.checked)}
            className="mt-1"
          />
          <span>
            I consent to local AI processing of my medical context and uploaded documents. This consent can be withdrawn at any time.
          </span>
        </label>
      </section>

      {(error || message) && (
        <p role={error ? "alert" : "status"} className={error ? "rounded-xl bg-red-50 p-3 text-sm text-red-800" : "rounded-xl bg-emerald-50 p-3 text-sm text-emerald-800"}>
          {error || message}
        </p>
      )}

      <section className="space-y-3" aria-labelledby="documents-heading">
        <h2 id="documents-heading" className="text-xl font-semibold">Your documents</h2>
        {documents.length === 0 && <p className="dashboard-card text-sm text-slate-600">No documents have been uploaded.</p>}
        {documents.map((document) => (
          <article key={document.id} className="dashboard-card flex flex-col justify-between gap-4 md:flex-row md:items-center">
            <div className="min-w-0">
              <h3 className="break-words font-semibold">{document.fileName}</h3>
              <p className="text-sm text-slate-500">
                {document.documentType.replaceAll("_", " ")} · {document.fileSize ? `${Math.ceil(document.fileSize / 1024)} KB` : "Size unavailable"}
              </p>
              <p className="mt-1 text-sm text-slate-700">
                Processing: {document.latestJob?.status ?? "Not requested"}
                {document.latestJob?.errorCode ? ` (${document.latestJob.errorCode})` : ""}
              </p>
            </div>
            <div className="flex flex-wrap gap-2">
              <button className="btn-ghost" type="button" onClick={() => void download(document)}>Download original</button>
              <button
                className="btn-ghost"
                type="button"
                onClick={() => void process(document)}
                disabled={busy || !consent || ["QUEUED", "PROCESSING"].includes(document.latestJob?.status ?? "")}
              >
                Request text extraction
              </button>
              {document.isImage && (
                <button
                  className="btn-ghost"
                  type="button"
                  onClick={() => void process(document, true)}
                  disabled={busy || !consent || !status?.imagingModelConfigured}
                >
                  Request image analysis
                </button>
              )}
              {document.latestJob?.status === "FAILED" && (
                <button
                  className="btn-ghost"
                  type="button"
                  onClick={() => void medicalAIService.retry(document.latestJob!.id).then(refresh).catch((cause) => setError(errorMessage(cause, "Retry failed.")))}
                  disabled={busy || !consent}
                >
                  Retry processing
                </button>
              )}
              {document.latestJob?.status === "COMPLETED" && (
                <button className="btn-primary" type="button" onClick={() => void showResults(document.id)}>
                  View extracted data
                </button>
              )}
            </div>
          </article>
        ))}
      </section>

      {selected && (
        <section className="dashboard-card space-y-4" aria-labelledby="result-heading">
          <h2 id="result-heading" className="text-xl font-semibold">Extracted report data</h2>
          <p className="text-sm">
            Classification: <strong>{selected.result.classification.replaceAll("_", " ")}</strong>
            {" · "}Review status: <strong>{selected.result.status.replaceAll("_", " ")}</strong>
          </p>
          <p className="rounded-xl bg-amber-50 p-3 text-sm text-amber-900">
            Machine-extracted content may be inaccurate. It is not a diagnosis or a verified laboratory result. Compare every field with the original document.
          </p>
          <div className="grid gap-4 md:grid-cols-2">
            <div>
              <h3 className="mb-2 font-semibold">Extracted fields (unverified)</h3>
              <ul className="space-y-2 text-sm">
                {selected.ocr.entities.map((entity) => (
                  <li key={entity.id} className="rounded-xl bg-slate-50 p-3">
                    <strong>{entity.entityType.replaceAll("_", " ")}</strong>: {entity.value} {entity.unit ?? ""}
                    <div className="text-xs text-slate-500">
                      Page {entity.sourcePage ?? "unknown"} · {entity.confidence == null ? "Confidence unavailable" : `${Math.round(entity.confidence * 100)}% confidence`}
                    </div>
                    <blockquote className="mt-1 border-l-2 border-slate-300 pl-2 text-slate-600">{entity.sourceExcerpt}</blockquote>
                  </li>
                ))}
                {selected.ocr.entities.length === 0 && <li>No structured fields were confidently extracted.</li>}
              </ul>
            </div>
            <div>
              <h3 className="mb-2 font-semibold">Extracted text</h3>
              <pre className="max-h-96 overflow-auto whitespace-pre-wrap rounded-xl bg-slate-50 p-3 text-xs">{selected.ocr.extractedText}</pre>
            </div>
          </div>

          {insight && (
            <div className="rounded-2xl border border-brand-200 bg-brand-50 p-4">
              <div className="mb-2 flex items-center justify-between gap-2">
                <h3 className="text-lg font-semibold">AI report intelligence</h3>
                <span className="rounded-full bg-white px-2 py-1 text-xs font-semibold uppercase text-brand-700">
                  {insight.riskLevel} risk
                </span>
              </div>
              <p className="text-sm text-slate-700">{insight.summary}</p>
              <div className="mt-3 grid gap-3 md:grid-cols-2">
                <div>
                  <p className="mb-2 text-sm font-semibold">Key signals</p>
                  <ul className="space-y-2 text-sm">
                    {insight.signals.map((signal) => (
                      <li key={`${signal.label}-${signal.value}`} className="rounded-xl bg-white p-2">
                        <strong>{signal.label}</strong>: {signal.value}{signal.unit}
                        <div className="text-xs text-slate-600">{signal.explanation}</div>
                      </li>
                    ))}
                  </ul>
                </div>
                <div>
                  <p className="mb-2 text-sm font-semibold">Suggested follow-up</p>
                  <ul className="space-y-2 text-sm">
                    {insight.followUpQuestions.map((question) => (
                      <li key={question} className="rounded-xl bg-white p-2">{question}</li>
                    ))}
                  </ul>
                </div>
              </div>
              <div className="mt-4 rounded-xl bg-white p-3">
                <label htmlFor="report-question" className="mb-2 block text-sm font-semibold">Ask about this report</label>
                <div className="flex flex-col gap-2 sm:flex-row">
                  <input
                    id="report-question"
                    value={chatQuestion}
                    onChange={(event) => setChatQuestion(event.target.value)}
                    placeholder="What should I watch next?"
                    className="input-field flex-1"
                  />
                  <button
                    type="button"
                    className="btn-primary"
                    onClick={() => void askIntelligenceQuestion(selected.result.documentId)}
                  >
                    Ask
                  </button>
                </div>
                {chatAnswer && (
                  <div className="mt-3 rounded-xl bg-slate-50 p-3 text-sm text-slate-700">
                    <strong>Answer:</strong> {chatAnswer}
                  </div>
                )}
              </div>
              <p className="mt-3 text-xs text-slate-600">{insight.disclaimer}</p>
            </div>
          )}

          <button className="btn-ghost" type="button" onClick={() => setSelected(null)}>Close results</button>
        </section>
      )}
    </main>
  );
}
