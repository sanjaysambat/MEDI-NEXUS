"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { useAuthStore } from "@/store/auth-store";

export default function InsuranceRootPage() {
  const router = useRouter();
  const session = useAuthStore((state) => state.session);

  useEffect(() => {
    if (!session) {
      router.replace("/login?redirect=/insurance");
      return;
    }
    const role = session.user.role;
    if (role === "PATIENT") {
      router.replace("/patient/insurance");
    } else {
      router.replace("/insurance/dashboard");
    }
  }, [session, router]);

  return null;
}
