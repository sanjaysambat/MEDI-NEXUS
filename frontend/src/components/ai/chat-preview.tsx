"use client";
import Link from "next/link";
import { Sparkles } from "lucide-react";
import { Disclaimer } from "@/components/ui/disclaimer";
import { useAuthStore } from "@/store/auth-store";

export function ChatPreview() {
  const session = useAuthStore((state) => state.session);
  const assistantRole = session?.user?.role;
  const canUseAssistant = assistantRole === "PATIENT" || assistantRole === "DOCTOR";
  const assistantHref = assistantRole === "DOCTOR" ? "/doctor/assistant" : "/patient/assistant";

  return (
    <div className="surface flex h-full flex-col overflow-hidden">
      <div className="flex items-center gap-3 border-b border-mist-200 px-5 py-4">
        <span className="grid h-10 w-10 place-items-center rounded-full bg-navy-900 text-cyan-300"><Sparkles aria-hidden className="h-5 w-5" /></span>
        <div><p className="font-semibold">MediNexus Assistant</p><p className="text-xs text-mist-600">Local, evidence-aware decision support</p></div>
      </div>
      <div className="flex flex-1 flex-col items-center justify-center gap-4 px-6 py-10 text-center">
        <p className="max-w-sm text-sm text-mist-700">
          Ask health-information questions, review your own records, or prepare a clinician-reviewed draft.
          The assistant never diagnoses or prescribes.
        </p>
        <Link href={canUseAssistant ? assistantHref : "/login"} className="rounded-control bg-brand-700 px-5 py-2.5 text-sm font-semibold text-white hover:bg-brand-800">
          {canUseAssistant ? "Open AI assistant" : "Sign in to continue"}
        </Link>
      </div>
      <div className="px-4 pb-4"><Disclaimer /></div>
    </div>
  );
}
