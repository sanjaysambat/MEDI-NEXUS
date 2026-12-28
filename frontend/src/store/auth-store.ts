import { create } from "zustand";
import { persist } from "zustand/middleware";
import {
  AuthRole,
  type AppRole,
  getRoleDefaultDashboard,
  ROLE_DEFAULT_DASHBOARD,
} from "@/constants/roles";
import { isDevDemoAllowed } from "@/lib/session-cookie";

export type { AuthRole, AppRole };

export type AuthUser = {
  id: string;
  email: string;
  fullName: string;
  role: AppRole;
  roles?: string[];
  emailVerified: boolean;
  isDemo?: boolean;
  qaUnified?: boolean;
};

export type AuthSession = {
  accessToken: string;
  refreshToken: string;
  tokenType: string;
  user: AuthUser;
};

type AuthStore = {
  session: AuthSession | null;
  setSession: (session: AuthSession) => void;
  clearSession: () => void;
};

/**
 * Purges legacy client-writable auth/role cookies from browser storage.
 * Authoritative HttpOnly session cookies are managed strictly server-side by `/api/auth/session`.
 */
export function syncAuthCookies(_session: AuthSession | null): void {
  if (typeof document === "undefined") return;

  // Never store mutable `medinexus_role` or `medinexus_token` in client JS cookies.
  document.cookie = "medinexus_role=; path=/; max-age=0; SameSite=Lax";
  if (!_session) {
    document.cookie = "medinexus_token=; path=/; max-age=0; SameSite=Lax";
  }
}

export const useAuthStore = create<AuthStore>()(
  persist(
    (set) => ({
      session: null,
      setSession: (session) => {
        if (session?.user?.isDemo && !isDevDemoAllowed()) {
          syncAuthCookies(null);
          set({ session: null });
          return;
        }
        syncAuthCookies(session);
        // Never persist or retain raw tokens in client storage when HttpOnly session is active
        const sanitized: AuthSession = {
          accessToken: "",
          refreshToken: "",
          tokenType: session.tokenType || "bearer",
          user: session.user,
        };
        set({ session: sanitized });
      },
      clearSession: () => {
        syncAuthCookies(null);
        set({ session: null });
      },
    }),
    {
      name: "medinexus-auth",
      partialize: (state) => ({
        session: state.session
          ? {
              accessToken: "",
              refreshToken: "",
              tokenType: state.session.tokenType || "bearer",
              user: state.session.user,
            }
          : null,
      }),
      onRehydrateStorage: () => (state) => {
        if (state) {
          if (state.session?.user?.isDemo && !isDevDemoAllowed()) {
            state.clearSession();
            return;
          }
          if (state.session && (state.session.accessToken || state.session.refreshToken)) {
            state.setSession(state.session);
            return;
          }
          syncAuthCookies(state.session);
        }
      },
    },
  ),
);

/**
 * Maps a user's role to their designated dashboard route.
 */
export function roleToDashboardPath(role?: string): string {
  return getRoleDefaultDashboard(role);
}

export { ROLE_DEFAULT_DASHBOARD };
