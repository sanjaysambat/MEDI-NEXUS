import { StatusBadge } from "@/components/ui/badge";
import type { AppointmentStatusType } from "@/types";

interface AppointmentStatusBadgeProps {
  status: AppointmentStatusType;
  className?: string;
}

export function AppointmentStatusBadge({ status, className }: AppointmentStatusBadgeProps) {
  const getTone = (s: AppointmentStatusType) => {
    switch (s) {
      case "CONFIRMED":
      case "COMPLETED":
        return "ok";
      case "PENDING":
      case "RESCHEDULED":
        return "warn";
      case "CANCELLED":
      case "NO_SHOW":
        return "danger";
      case "CHECKED_IN":
      case "IN_PROGRESS":
        return "info";
      default:
        return "info";
    }
  };

  const getLabel = (s: AppointmentStatusType) => {
    return s.replace("_", " ").toLowerCase().replace(/\b\w/g, l => l.toUpperCase());
  };

  return (
    <StatusBadge 
      status={getLabel(status)} 
      tone={getTone(status)} 
      className={className} 
    />
  );
}
