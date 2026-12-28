"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { ConsultationWorkspace } from "@/features/telemedicine/ConsultationWorkspace";
import { useAuthStore } from "@/store/auth-store";
import { isRolesAuthorizedForRoute } from "@/constants/roles";
import { isDevDemoAllowed, isStagingQaAllowed } from "@/lib/session-cookie";

export default function ConsultationPage() {
  const router = useRouter();
  const session = useAuthStore((state) => state.session);
  const [mounted, setMounted] = useState(false);

  useEffect(() => setMounted(true), []);
  useEffect(() => {
    if (mounted && !session) router.replace("/login");
  }, [mounted, router, session]);

  if (!mounted || !session) return null;
  const isAuthorized = isRolesAuthorizedForRoute(
    session.user.roles,
    session.user.role,
    "/consultation",
    {
      allowFrontendOnlyRoles: Boolean(session.user.isDemo && isDevDemoAllowed()),
      allowQaUnified: Boolean(session.user.qaUnified && isStagingQaAllowed()),
    },
  );
  if (!isAuthorized) {
    return <p role="alert" className="p-6 text-sm text-red-800">This workspace is limited to its patient and assigned doctor.</p>;
  }
  return <ConsultationWorkspace />;
}
