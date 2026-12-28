import { AlertTriangle, Phone, Ambulance } from "lucide-react";

interface EmergencyBannerProps {
  emergency: boolean;
  ambulance: boolean;
  phone?: string;
}

export function EmergencyBanner({ emergency, ambulance, phone }: EmergencyBannerProps) {
  if (!emergency) return null;

  return (
    <div className="bg-red-50 border border-red-100 rounded-xl p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
      <div className="flex items-center gap-3 text-red-700">
        <AlertTriangle className="w-6 h-6 shrink-0" />
        <div>
          <h4 className="font-semibold text-lg">24/7 Emergency Services Available</h4>
          {ambulance && <p className="text-sm flex items-center gap-1 mt-1"><Ambulance className="w-4 h-4" /> Ambulance Service Available</p>}
        </div>
      </div>
      {phone && (
        <a href={`tel:${phone}`} className="flex items-center gap-2 bg-red-600 hover:bg-red-700 text-white px-4 py-2 rounded-lg font-medium transition-colors shrink-0 whitespace-nowrap">
          <Phone className="w-4 h-4" />
          {phone}
        </a>
      )}
    </div>
  );
}
