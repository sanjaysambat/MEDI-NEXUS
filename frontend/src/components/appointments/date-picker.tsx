"use client";

import { useState } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { cn } from "@/lib/utils";

interface DatePickerProps {
  selected?: string; // YYYY-MM-DD
  onChange: (date: string) => void;
  minDate?: string;
  disabledDates?: string[];
  className?: string;
}

export function DatePicker({ selected, onChange, minDate, disabledDates = [], className }: DatePickerProps) {
  const [currentMonth, setCurrentMonth] = useState(() => {
    if (selected) return new Date(selected);
    return new Date();
  });

  const year = currentMonth.getFullYear();
  const month = currentMonth.getMonth();

  const daysInMonth = new Date(year, month + 1, 0).getDate();
  const firstDayOfMonth = new Date(year, month, 1).getDay();

  const handlePrevMonth = () => setCurrentMonth(new Date(year, month - 1, 1));
  const handleNextMonth = () => setCurrentMonth(new Date(year, month + 1, 1));

  const isDateDisabled = (dateStr: string) => {
    if (minDate && dateStr < minDate) return true;
    if (disabledDates.includes(dateStr)) return true;
    return false;
  };

  const renderDays = () => {
    const days = [];
    for (let i = 0; i < firstDayOfMonth; i++) {
      days.push(<div key={`empty-${i}`} className="h-10 w-10" />);
    }
    
    for (let i = 1; i <= daysInMonth; i++) {
      const d = new Date(year, month, i);
      const dateStr = d.toISOString().split("T")[0];
      const disabled = isDateDisabled(dateStr);
      const isSelected = selected === dateStr;

      days.push(
        <button
          key={dateStr}
          disabled={disabled}
          onClick={() => onChange(dateStr)}
          className={cn(
            "h-10 w-10 rounded-full flex items-center justify-center text-sm transition-colors",
            disabled ? "text-slate-300 cursor-not-allowed" : "hover:bg-medical-50 text-navy-900",
            isSelected && !disabled && "bg-medical-600 text-white hover:bg-medical-700"
          )}
        >
          {i}
        </button>
      );
    }
    return days;
  };

  return (
    <div className={cn("p-4 bg-white rounded-card shadow-sm border border-mist inline-block", className)}>
      <div className="flex items-center justify-between mb-4">
        <button onClick={handlePrevMonth} className="p-1 hover:bg-slate-100 rounded-full">
          <ChevronLeft className="w-5 h-5 text-slate-600" />
        </button>
        <div className="font-semibold text-navy-900">
          {currentMonth.toLocaleString('default', { month: 'long', year: 'numeric' })}
        </div>
        <button onClick={handleNextMonth} className="p-1 hover:bg-slate-100 rounded-full">
          <ChevronRight className="w-5 h-5 text-slate-600" />
        </button>
      </div>
      <div className="grid grid-cols-7 gap-1 text-center text-xs font-medium text-slate-500 mb-2">
        {['Su', 'Mo', 'Tu', 'We', 'Th', 'Fr', 'Sa'].map(d => <div key={d}>{d}</div>)}
      </div>
      <div className="grid grid-cols-7 gap-1">
        {renderDays()}
      </div>
    </div>
  );
}
