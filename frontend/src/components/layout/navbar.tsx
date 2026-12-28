"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { Menu, X } from "lucide-react";
import { Logo } from "@/components/brand/logo";
import { linkButton } from "@/components/ui/button";
import { publicNav } from "@/constants/nav";
import { useHasHydrated } from "@/hooks/use-hydrated";
import { cn } from "@/lib/utils";
import { useAuthStore } from "@/store/auth-store";
import { resolveAuthorizedDashboardRoute } from "@/constants/roles";
import { isDevDemoAllowed } from "@/lib/session-cookie";
import { logoutAndClearSession } from "@/services/auth.service";

export function Navbar() {
  const [scrolled, setScrolled] = useState(false);
  const [open, setOpen] = useState(false);
  const hydrated = useHasHydrated();
  const session = useAuthStore((state) => state.session);
  const dashboardHref = session
    ? resolveAuthorizedDashboardRoute(session.user.roles, session.user.role, {
        isDemo: Boolean(session.user.isDemo && isDevDemoAllowed()),
      })
    : "/login";
  const signedIn = hydrated && Boolean(session);

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 8);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  return (
    <header className={cn("sticky top-0 z-40 transition-all duration-base", scrolled ? "border-b border-mist-200 bg-white/90 backdrop-blur" : "bg-transparent")}>
      <div className="container-page flex h-16 items-center justify-between">
        <Link href="/" aria-label="MediNexus AI home"><Logo /></Link>
        <nav aria-label="Primary" className="hidden items-center gap-1 lg:flex">
          {publicNav.map((n) => (
            <Link key={n.label} href={n.href} className="rounded-control px-3 py-2 text-sm font-medium text-navy-800 hover:bg-mist-100">{n.label}</Link>
          ))}
        </nav>
        <div className="hidden items-center gap-2 lg:flex">
          {signedIn ? (
            <>
              <Link href={dashboardHref} className={linkButton("primary", "sm")}>Dashboard</Link>
              <button type="button" className={linkButton("ghost", "sm")} onClick={() => void logoutAndClearSession()}>
                Sign out
              </button>
            </>
          ) : (
            <>
              <Link href="/login" className={linkButton("ghost", "sm")}>Sign In</Link>
              <Link href="/signup" className={linkButton("primary", "sm")}>Get Started</Link>
            </>
          )}
        </div>
        <button className="grid h-10 w-10 place-items-center rounded-control hover:bg-mist-100 lg:hidden" aria-label={open ? "Close menu" : "Open menu"}
          aria-expanded={open} aria-controls="mobile-menu" onClick={() => setOpen((o) => !o)}>
          {open ? <X aria-hidden /> : <Menu aria-hidden />}
        </button>
      </div>
      <AnimatePresence>
        {open && (
          <motion.div id="mobile-menu" initial={{ height: 0, opacity: 0 }} animate={{ height: "auto", opacity: 1 }} exit={{ height: 0, opacity: 0 }}
            transition={{ duration: 0.25 }} className="overflow-hidden border-b border-mist-200 bg-white lg:hidden">
            <nav aria-label="Mobile" className="container-page flex flex-col gap-1 py-3">
              {publicNav.map((n) => (
                <Link key={n.label} href={n.href} onClick={() => setOpen(false)} className="rounded-control px-3 py-3 text-base font-medium hover:bg-mist-100">{n.label}</Link>
              ))}
              <div className="mt-2 grid grid-cols-2 gap-2">
                {signedIn ? (
                  <>
                    <Link href={dashboardHref} onClick={() => setOpen(false)} className={linkButton("primary")}>Dashboard</Link>
                    <button type="button" className={linkButton("secondary")} onClick={() => { void logoutAndClearSession(); setOpen(false); }}>
                      Sign out
                    </button>
                  </>
                ) : (
                  <>
                    <Link href="/login" className={linkButton("secondary")}>Sign In</Link>
                    <Link href="/signup" className={linkButton("primary")}>Get Started</Link>
                  </>
                )}
              </div>
            </nav>
          </motion.div>
        )}
      </AnimatePresence>
    </header>
  );
}
