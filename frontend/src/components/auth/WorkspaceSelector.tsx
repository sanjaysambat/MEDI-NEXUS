"use client";

import React, { useEffect, useId, useMemo, useRef, useState } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { Check, ChevronDown, Layers, Search, Zap } from "lucide-react";
import { WORKSPACE_OPTIONS, type WorkspaceOption } from "@/constants/workspaces";
import type { LoginTheme } from "./HospitalLoginScene";

const QUICK_ACCESS_IDS = new Set(["doctor", "patient", "lab", "pharmacist", "paramedic"]);

export interface WorkspaceSelectorProps {
  theme: LoginTheme;
  selectedWorkspaceId: string;
  onSelectWorkspace: (workspace: WorkspaceOption) => void;
  quickAccessAllowed?: boolean;
  onQuickDemoAccess?: (workspace: WorkspaceOption) => void;
}

/**
 * Reusable searchable 15-workspace dropdown selector matching the MediNexus Hospital
 * Lavender/Purple reference Login Card. Starts in compact single-card view matching the
 * reference and expands cleanly into a keyboard-accessible searchable listbox on click/type.
 */
export function WorkspaceSelector({
  theme,
  selectedWorkspaceId,
  onSelectWorkspace,
  quickAccessAllowed = false,
  onQuickDemoAccess,
}: WorkspaceSelectorProps) {
  const isDark = theme === "dark";
  const uid = useId();
  const rootRef = useRef<HTMLDivElement | null>(null);
  const listboxRef = useRef<HTMLDivElement | null>(null);

  const [isOpen, setIsOpen] = useState<boolean>(false);
  const [mode, setMode] = useState<"select" | "quick">("select");
  const [query, setQuery] = useState<string>("");
  const [activeIndex, setActiveIndex] = useState<number>(0);

  const selectedWorkspace = useMemo(() => {
    return (
      WORKSPACE_OPTIONS.find((w) => w.id === selectedWorkspaceId) ?? WORKSPACE_OPTIONS[0]
    );
  }, [selectedWorkspaceId]);

  const filteredWorkspaces = useMemo(() => {
    const baseList =
      mode === "quick"
        ? WORKSPACE_OPTIONS.filter((w) => QUICK_ACCESS_IDS.has(w.id))
        : WORKSPACE_OPTIONS;

    const q = query.trim().toLowerCase();
    if (!q) return baseList;

    return baseList.filter((w) => {
      const shortLabel = (w.shortLabel ?? w.name).toLowerCase();
      const shortPurpose = (w.shortPurpose ?? w.purpose).toLowerCase();
      return (
        shortLabel.includes(q) ||
        w.name.toLowerCase().includes(q) ||
        shortPurpose.includes(q) ||
        w.purpose.toLowerCase().includes(q)
      );
    });
  }, [mode, query]);

  useEffect(() => {
    if (filteredWorkspaces.length === 0) {
      setActiveIndex(0);
      return;
    }
    const currentIdx = filteredWorkspaces.findIndex((w) => w.id === selectedWorkspaceId);
    setActiveIndex(currentIdx >= 0 ? currentIdx : 0);
  }, [filteredWorkspaces, selectedWorkspaceId]);

  useEffect(() => {
    if (!isOpen || !listboxRef.current) return;
    const activeOption = listboxRef.current.querySelector<HTMLElement>(
      `[data-ws-idx="${activeIndex}"]`,
    );
    activeOption?.scrollIntoView({ block: "nearest" });
  }, [activeIndex, isOpen]);

  useEffect(() => {
    const onOutside = (e: MouseEvent) => {
      if (rootRef.current && !rootRef.current.contains(e.target as Node)) {
        setIsOpen(false);
      }
    };
    document.addEventListener("mousedown", onOutside);
    return () => document.removeEventListener("mousedown", onOutside);
  }, []);

  function commitSelection(ws: WorkspaceOption) {
    onSelectWorkspace(ws);
    setQuery("");
    setIsOpen(false);
  }

  function handleSearchKeyDown(e: React.KeyboardEvent<HTMLInputElement>) {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      if (!isOpen) setIsOpen(true);
      setActiveIndex((prev) =>
        filteredWorkspaces.length ? (prev + 1) % filteredWorkspaces.length : 0,
      );
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      if (!isOpen) setIsOpen(true);
      setActiveIndex((prev) =>
        filteredWorkspaces.length
          ? (prev - 1 + filteredWorkspaces.length) % filteredWorkspaces.length
          : 0,
      );
    } else if (e.key === "Enter" && isOpen && filteredWorkspaces[activeIndex]) {
      e.preventDefault();
      commitSelection(filteredWorkspaces[activeIndex]);
    } else if (e.key === "Escape") {
      e.preventDefault();
      setIsOpen(false);
    }
  }

  const SelectedIcon = selectedWorkspace.icon;

  return (
    <div ref={rootRef} className="space-y-2.5">
      {/* Dual Pill Switcher matching reference card ("Select Workspace" | "Quick Access") */}
      <div
        role="tablist"
        aria-label="Workspace selector mode"
        className={`grid grid-cols-2 rounded-full border p-0.5 transition-colors ${
          isDark
            ? "border-purple-400/35 bg-[#12072f]/90"
            : "border-purple-200/80 bg-[#f6f1ff]"
        }`}
      >
        <button
          type="button"
          role="tab"
          aria-selected={mode === "select"}
          onClick={() => {
            setMode("select");
            setIsOpen(true);
          }}
          className={`flex items-center justify-center gap-1.5 rounded-full px-3 py-1.5 text-[11.5px] font-semibold transition-all focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-purple-500 ${
            mode === "select"
              ? "bg-gradient-to-r from-[#7c3aed] via-[#9333ea] to-[#c026d3] text-white shadow-[0_4px_14px_rgba(147,51,234,0.38)]"
              : isDark
                ? "text-purple-200/80 hover:text-white"
                : "text-slate-700 hover:text-slate-900"
          }`}
        >
          <Layers className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          <span>Select Workspace</span>
        </button>

        <button
          type="button"
          role="tab"
          aria-selected={mode === "quick"}
          onClick={() => {
            setMode("quick");
            setIsOpen(true);
          }}
          className={`flex items-center justify-center gap-1.5 rounded-full px-3 py-1.5 text-[11.5px] font-semibold transition-all focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-purple-500 ${
            mode === "quick"
              ? "bg-gradient-to-r from-[#7c3aed] via-[#9333ea] to-[#c026d3] text-white shadow-[0_4px_14px_rgba(147,51,234,0.38)]"
              : isDark
                ? "text-purple-200/80 hover:text-white"
                : "text-slate-700 hover:text-slate-900"
          }`}
        >
          <Zap className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          <span>Quick Access</span>
        </button>
      </div>

      {/* Unified Search Combobox Bar */}
      <div
        className={`flex items-center gap-2 rounded-full border px-3.5 py-2 transition-colors ${
          isDark
            ? "border-purple-400/35 bg-[#12072f]/80"
            : "border-purple-200/90 bg-white/95 shadow-2xs"
        }`}
      >
        <Search
          className={`h-3.5 w-3.5 shrink-0 ${
            isDark ? "text-purple-300" : "text-slate-500"
          }`}
          aria-hidden="true"
        />
        <input
          id={`${uid}-ws-search`}
          type="text"
          role="combobox"
          aria-label="Search workspace"
          aria-expanded={isOpen}
          aria-controls={`${uid}-ws-listbox`}
          aria-activedescendant={
            isOpen && filteredWorkspaces[activeIndex]
              ? `${uid}-opt-${filteredWorkspaces[activeIndex].id}`
              : undefined
          }
          value={query}
          onClick={() => setIsOpen(true)}
          onFocus={() => setIsOpen(true)}
          onChange={(e) => {
            setQuery(e.target.value);
            if (!isOpen) setIsOpen(true);
          }}
          onKeyDown={handleSearchKeyDown}
          placeholder="Search your workspace (e.g., Doctor, Patient, Laboratory...)"
          className={`w-full bg-transparent text-[11.5px] font-medium focus:outline-none ${
            isDark
              ? "text-white placeholder:text-purple-200/60"
              : "text-slate-800 placeholder:text-slate-500"
          }`}
        />
        <button
          type="button"
          onClick={() => setIsOpen((v) => !v)}
          aria-label={isOpen ? "Collapse workspace options" : "Expand workspace options"}
          aria-expanded={isOpen}
          className={`inline-flex min-h-[24px] min-w-[24px] shrink-0 items-center justify-center rounded-full p-1 transition ${
            isDark
              ? "text-purple-200 hover:bg-purple-400/20"
              : "text-slate-600 hover:bg-purple-100"
          }`}
        >
          <ChevronDown
            className={`h-3.5 w-3.5 transition-transform duration-200 ${
              isOpen ? "rotate-180" : "rotate-0"
            }`}
            aria-hidden="true"
          />
        </button>
      </div>

      {/* Selected Workspace Card (Default Compact View matching Reference Screenshot) or Open Dropdown */}
      <div className="relative">
        {!isOpen && (
          <button
            type="button"
            onClick={() => setIsOpen(true)}
            aria-label={`Selected workspace: ${selectedWorkspace.shortLabel ?? selectedWorkspace.name}. Click to change.`}
            className={`flex w-full items-center justify-between gap-3 rounded-2xl border px-3 py-2.5 text-left transition ${
              isDark
                ? "border-purple-400/45 bg-gradient-to-r from-[#2e1065]/90 via-[#3b0764]/85 to-[#4c1d95]/85 text-white shadow-[0_0_20px_rgba(168,85,247,0.28)] hover:border-purple-300/70"
                : "border-purple-200/90 bg-gradient-to-r from-[#f3ebff] via-[#efe5ff] to-[#f5edff] text-slate-900 shadow-xs hover:border-purple-300"
            }`}
          >
            <div className="flex items-center gap-3 min-w-0">
              <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-[#7c3aed] via-[#9333ea] to-[#c026d3] text-white shadow-sm">
                <SelectedIcon className="h-[18px] w-[18px]" aria-hidden="true" />
              </span>
              <div className="min-w-0">
                <div className="truncate text-[13px] font-bold leading-tight">
                  {selectedWorkspace.shortLabel ?? selectedWorkspace.name}
                </div>
                <div
                  className={`truncate text-[11px] mt-0.5 ${
                    isDark ? "text-purple-100/85" : "text-slate-600"
                  }`}
                >
                  {selectedWorkspace.shortPurpose ?? selectedWorkspace.purpose}
                </div>
              </div>
            </div>
            <Check
              className={`h-4 w-4 shrink-0 stroke-[2.5] ${
                isDark ? "text-fuchsia-300" : "text-[#6d28d9]"
              }`}
              aria-hidden="true"
            />
          </button>
        )}

        <AnimatePresence initial={false}>
          {isOpen && (
            <motion.div
              initial={{ height: 0, opacity: 0 }}
              animate={{ height: "auto", opacity: 1 }}
              exit={{ height: 0, opacity: 0 }}
              transition={{ duration: 0.18, ease: "easeOut" }}
              className={`overflow-hidden rounded-2xl border transition-colors ${
                isDark
                  ? "border-purple-400/45 bg-[#10052c]/95 shadow-xl"
                  : "border-purple-200 bg-white/95 shadow-lg"
              }`}
            >
              <div
                id={`${uid}-ws-listbox`}
                ref={listboxRef}
                role="listbox"
                aria-label="15 Healthcare Workspaces"
                className="mnx-ws-scroll max-h-[198px] overflow-y-auto p-1.5 space-y-0.5"
              >
                {filteredWorkspaces.length === 0 ? (
                  <div
                    className={`px-3 py-4 text-center text-xs ${
                      isDark ? "text-purple-200/70" : "text-slate-500"
                    }`}
                  >
                    No workspace matches &ldquo;{query}&rdquo;.
                  </div>
                ) : (
                  filteredWorkspaces.map((ws, idx) => {
                    const IconComponent = ws.icon;
                    const isSelected = ws.id === selectedWorkspaceId;
                    const isKeyboardActive = idx === activeIndex;
                    const title = ws.shortLabel ?? ws.name;
                    const subtitle = ws.shortPurpose ?? ws.purpose;

                    return (
                      <button
                        key={ws.id}
                        id={`${uid}-opt-${ws.id}`}
                        data-ws-idx={idx}
                        type="button"
                        role="option"
                        aria-selected={isSelected}
                        onMouseEnter={() => setActiveIndex(idx)}
                        onClick={() => commitSelection(ws)}
                        className={`flex w-full items-center justify-between gap-2.5 rounded-xl px-2.5 py-1.5 text-left transition-all ${
                          isSelected
                            ? isDark
                              ? "bg-gradient-to-r from-[#7c3aed]/90 to-[#c026d3]/85 text-white"
                              : "bg-[#ede5ff] text-slate-900"
                            : isKeyboardActive
                              ? isDark
                                ? "bg-purple-500/20 text-white"
                                : "bg-purple-50 text-slate-900"
                              : isDark
                                ? "text-slate-100 hover:bg-purple-500/15"
                                : "text-slate-800 hover:bg-purple-50/70"
                        }`}
                      >
                        <div className="flex items-center gap-2.5 min-w-0">
                          <span
                            className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-lg ${
                              isSelected
                                ? "bg-gradient-to-br from-[#7c3aed] to-[#c026d3] text-white"
                                : isDark
                                  ? "bg-purple-950/80 text-purple-300"
                                  : "bg-purple-100/80 text-purple-700"
                            }`}
                          >
                            <IconComponent className="h-[16px] w-[16px]" aria-hidden="true" />
                          </span>

                          <div className="min-w-0">
                            <div className="truncate text-[12.5px] font-bold leading-tight">
                              {title}
                            </div>
                            <div
                              className={`truncate text-[10px] leading-tight mt-0.5 ${
                                isSelected
                                  ? isDark
                                    ? "text-purple-100"
                                    : "text-slate-600"
                                  : isDark
                                    ? "text-purple-200/70"
                                    : "text-slate-500"
                              }`}
                            >
                              {subtitle}
                            </div>
                          </div>
                        </div>

                        {isSelected && (
                          <Check
                            className={`h-4 w-4 shrink-0 stroke-[2.5] ${
                              isDark ? "text-white" : "text-[#6d28d9]"
                            }`}
                            aria-hidden="true"
                          />
                        )}
                      </button>
                    );
                  })
                )}
              </div>

            </motion.div>
          )}
        </AnimatePresence>
      </div>

      {mode === "quick" && quickAccessAllowed && onQuickDemoAccess && (
        <button
          type="button"
          onClick={() => onQuickDemoAccess(selectedWorkspace)}
          className={`w-full rounded-xl border px-3 py-2 text-[11.5px] font-semibold transition ${
            isDark
              ? "border-purple-400/40 bg-purple-950/70 text-purple-100 hover:bg-purple-900/70"
              : "border-purple-200 bg-purple-100/85 text-purple-900 hover:bg-purple-200/75"
          }`}
        >
          Dev Quick Access: Preview {selectedWorkspace.shortLabel ?? selectedWorkspace.name}
        </button>
      )}
    </div>
  );
}
