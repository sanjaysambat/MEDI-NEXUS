import Link from "next/link";
import { Logo } from "@/components/brand/logo";

export function Footer() {
  return (
    <footer className="bg-navy-900 text-mist-200">
      <div className="container-page grid gap-8 py-12 md:grid-cols-[1.4fr_1fr_1fr]">
        <div className="space-y-3">
          <Logo onDark />
          <p className="max-w-sm text-sm text-mist-400">Your Health. Our Intelligence. A Better Tomorrow.</p>
          <p className="max-w-sm text-xs text-mist-400">AI features provide decision support only and do not replace a qualified healthcare professional. In an emergency, contact your local emergency number.</p>
        </div>
        <nav aria-label="Platform" className="space-y-2 text-sm">
          <p className="font-semibold text-white">Platform</p>
          <Link className="block hover:text-white" href="/find-doctor">Find a doctor</Link>
          <Link className="block hover:text-white" href="/hospitals">Hospitals</Link>
          <Link className="block hover:text-white" href="/patient/dashboard">Patient portal</Link>
        </nav>
        <nav aria-label="Professionals" className="space-y-2 text-sm">
          <p className="font-semibold text-white">For professionals</p>
          <Link className="block hover:text-white" href="/doctor/dashboard">Doctors</Link>
          <Link className="block hover:text-white" href="/hospital/dashboard">Hospitals</Link>
          <Link className="block hover:text-white" href="/admin/dashboard">Administration</Link>
        </nav>
      </div>
      <div className="border-t border-white/10 py-4 text-center text-xs text-mist-400">© {new Date().getFullYear()} MediNexus AI. Prototype interface with sample data.</div>
    </footer>
  );
}
