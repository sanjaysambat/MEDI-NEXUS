"use client";

import { cn } from "@/lib/utils";

interface Tab {
  key: string;
  label: string;
}

interface TabsProps {
  tabs: Tab[];
  active: string;
  onChange: (key: string) => void;
  className?: string;
}

export function Tabs({ tabs, active, onChange, className }: TabsProps) {
  return (
    <div className={cn("flex space-x-1 overflow-x-auto border-b border-mist p-1", className)}>
      {tabs.map((tab) => {
        const isActive = active === tab.key;
        return (
          <button
            key={tab.key}
            onClick={() => onChange(tab.key)}
            className={cn(
              "px-4 py-2 text-sm font-medium rounded-t-lg whitespace-nowrap transition-colors",
              isActive
                ? "text-medical-600 border-b-2 border-medical-600 bg-medical-50/50"
                : "text-slate-500 hover:text-navy-900 hover:bg-slate-50"
            )}
          >
            {tab.label}
          </button>
        );
      })}
    </div>
  );
}
