"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { ShieldAlert, LogOut, Home } from "lucide-react";
import { useAuthStore } from "@/store/auth-store";
import { resolveAuthorizedDashboardRoute } from "@/constants/roles";
import { isDevDemoAllowed } from "@/lib/session-cookie";
import { logoutAndClearSession } from "@/services/auth.service";
import { Button } from "@/components/ui/button";

export default function UnauthorizedPage() {
  const router = useRouter();
  const session = useAuthStore((state) => state.session);

  const destination = session
    ? resolveAuthorizedDashboardRoute(session.user?.roles, session.user?.role, {
        isDemo: Boolean(session.user?.isDemo && isDevDemoAllowed()),
      })
    : "/login";

  const handleSignOut = async () => {
    await logoutAndClearSession();
    router.replace("/login");
  };

  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-slate-50 px-4 py-12 sm:px-6 lg:px-8">
      <div className="w-full max-w-md space-y-8 rounded-2xl border border-slate-200/80 bg-white p-8 shadow-sm text-center">
        <div className="mx-auto flex h-16 w-16 items-center justify-center rounded-2xl bg-amber-50 border border-amber-200 text-amber-600">
          <ShieldAlert className="h-8 w-8" aria-hidden="true" />
        </div>

        <div>
          <span className="inline-flex items-center rounded-full bg-amber-100 px-3 py-1 text-xs font-semibold text-amber-800">
            403 Restricted Access
          </span>
          <h1 className="mt-3 text-2xl font-bold tracking-tight text-slate-900">
            Authorization Required
          </h1>
          <p className="mt-2 text-sm text-slate-600">
            You do not have the required role privileges to access this clinical or administrative workspace.
          </p>
        </div>

        {session?.user && (
          <div className="rounded-xl bg-slate-50 p-3.5 border border-slate-200 text-left text-xs text-slate-600 space-y-1">
            <div className="flex justify-between">
              <span className="text-slate-400 font-medium">Signed In As:</span>
              <span className="font-semibold text-slate-800 truncate max-w-[200px]">{session.user.fullName || session.user.email}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-400 font-medium">Assigned Role:</span>
              <span className="font-semibold text-sky-700">{session.user.role.replace("_", " ")}</span>
            </div>
          </div>
        )}

        <div className="flex flex-col gap-3 pt-2">
          <Link href={destination} className="w-full">
            <Button className="w-full flex items-center justify-center gap-2 bg-sky-600 hover:bg-sky-700 text-white font-medium">
              <Home className="h-4 w-4" />
              Go to Authorized Dashboard
            </Button>
          </Link>

          <button
            onClick={handleSignOut}
            className="inline-flex w-full items-center justify-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-sm font-semibold text-slate-700 shadow-xs hover:bg-slate-50 transition"
          >
            <LogOut className="h-4 w-4 text-slate-500" />
            Switch Account
          </button>
        </div>
      </div>
    </div>
  );
}
