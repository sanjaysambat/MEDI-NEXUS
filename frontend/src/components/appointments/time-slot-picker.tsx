"use client";

import { cn } from "@/lib/utils";
import type { TimeSlot } from "@/types";
import { Skeleton } from "@/components/ui/skeleton";

interface TimeSlotPickerProps {
  slots?: TimeSlot[];
  selected?: string;
  onSelect: (time: string) => void;
  isLoading?: boolean;
  className?: string;
}

export function TimeSlotPicker({ slots, selected, onSelect, isLoading, className }: TimeSlotPickerProps) {
  if (isLoading) {
    return (
      <div className={cn("grid grid-cols-3 sm:grid-cols-4 gap-2", className)}>
        {Array.from({ length: 12 }).map((_, i) => (
          <Skeleton key={i} className="h-10 w-full rounded-lg" />
        ))}
      </div>
    );
  }

  if (!slots || slots.length === 0) {
    return <div className="text-slate-500 text-center p-4">No slots available for this date.</div>;
  }

  return (
    <div className={cn("grid grid-cols-3 sm:grid-cols-4 gap-2", className)}>
      {slots.map((slot) => (
        <button
          key={slot.time}
          disabled={!slot.available}
          onClick={() => onSelect(slot.time)}
          className={cn(
            "px-3 py-2 text-sm font-medium rounded-lg border transition-colors",
            !slot.available
              ? "bg-slate-50 text-slate-400 border-slate-100 cursor-not-allowed"
              : selected === slot.time
              ? "bg-medical-600 text-white border-medical-600"
              : "bg-white text-navy-900 border-mist hover:border-medical-500 hover:text-medical-600"
          )}
        >
          {slot.time}
        </button>
      ))}
    </div>
  );
}
