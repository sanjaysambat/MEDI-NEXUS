import { CheckCircle2 } from "lucide-react";

interface FacilityListProps {
  facilities: string[];
}

export function FacilityList({ facilities }: FacilityListProps) {
  if (!facilities?.length) return <p className="text-slate-500 text-sm">No facilities listed.</p>;

  return (
    <div className="grid sm:grid-cols-2 md:grid-cols-3 gap-4">
      {facilities.map((facility, i) => (
        <div key={i} className="flex items-center gap-2">
          <CheckCircle2 className="w-5 h-5 text-teal-brand shrink-0" />
          <span className="text-sm text-navy-900">{facility}</span>
        </div>
      ))}
    </div>
  );
}
