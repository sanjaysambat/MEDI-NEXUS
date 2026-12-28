import type { HospitalDepartment } from "@/types";

interface DepartmentCardProps {
  department: HospitalDepartment;
}

export function DepartmentCard({ department }: DepartmentCardProps) {
  return (
    <div className="bg-white rounded-card shadow-sm border border-mist p-5 hover:border-medical-500 transition-colors">
      <h3 className="text-lg font-semibold text-navy-900 mb-2">{department.name}</h3>
      {department.description && (
        <p className="text-sm text-slate-600 mb-4 line-clamp-2">{department.description}</p>
      )}
      <div className="flex justify-between items-center text-sm">
        <span className={department.isActive ? "text-green-600 font-medium" : "text-slate-400"}>
          {department.isActive ? "Active" : "Inactive"}
        </span>
      </div>
    </div>
  );
}
