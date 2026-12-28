import type { HospitalServiceItem } from "@/types";
import { Stethoscope } from "lucide-react";

interface ServiceCardProps {
  service: HospitalServiceItem;
}

export function ServiceCard({ service }: ServiceCardProps) {
  return (
    <div className="bg-white rounded-card shadow-sm border border-mist p-5 flex items-start gap-4 hover:shadow-md transition-shadow">
      <div className="bg-medical-50 text-medical-600 p-3 rounded-xl">
        <Stethoscope className="w-6 h-6" />
      </div>
      <div>
        <h3 className="font-semibold text-navy-900">{service.name}</h3>
        <p className="text-xs text-medical-600 font-medium mt-1 uppercase tracking-wider">{service.serviceType}</p>
        {service.description && (
          <p className="text-sm text-slate-600 mt-2">{service.description}</p>
        )}
      </div>
    </div>
  );
}
