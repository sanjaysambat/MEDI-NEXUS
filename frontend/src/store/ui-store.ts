import { create } from "zustand";
import { persist } from "zustand/middleware";

export type UIThemeMode = "light" | "dark";

type UIState = {
  sidebarOpen: boolean;
  theme: UIThemeMode;
  toggleSidebar: () => void;
  closeSidebar: () => void;
  setTheme: (theme: UIThemeMode) => void;
  toggleTheme: () => void;
};

export const useUIStore = create<UIState>()(
  persist(
    (set) => ({
      sidebarOpen: false,
      theme: "light",
      toggleSidebar: () => set((s) => ({ sidebarOpen: !s.sidebarOpen })),
      closeSidebar: () => set({ sidebarOpen: false }),
      setTheme: (theme) => set({ theme }),
      toggleTheme: () => set((s) => ({ theme: s.theme === "dark" ? "light" : "dark" })),
    }),
    {
      name: "medinexus-ui-theme",
      partialize: (state) => ({ theme: state.theme }),
    },
  ),
);
