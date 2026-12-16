import type { DepartmentDoctorCount } from "@mediconnect/shared-types";
import { StatePanel } from "@mediconnect/ui";
import { DashboardCard } from "./DashboardCard";

export interface DoctorsByDepartmentProps {
  departments: readonly DepartmentDoctorCount[];
  className?: string;
  delayMs?: number;
}

export function DoctorsByDepartment({ departments, className, delayMs }: DoctorsByDepartmentProps) {
  const max = Math.max(1, ...departments.map((d) => d.doctor_count));

  return (
    <DashboardCard
      title="Doctors by Department"
      description="Active doctors per department. A doctor can belong to more than one department."
      className={className}
      delayMs={delayMs}
    >
      {departments.length === 0 ? (
        <StatePanel
          variant="empty"
          title="No Department Data"
          description="No hospital departments or active doctor assignments have been configured yet."
        />
      ) : (
        <ul className="max-h-[360px] space-y-4 overflow-y-auto pr-1">
          {departments.map((department, index) => {
            const widthPct = Math.round((department.doctor_count / max) * 100);
            return (
              <li key={department.department_id}>
                <div className="flex items-baseline justify-between gap-3">
                  <span className="min-w-0 truncate text-[13px] font-medium text-[#14213D]">
                    {department.department_name}
                    {!department.is_active && (
                      <span className="ml-2 rounded border border-slate-200 px-1.5 py-px text-[10px] font-medium text-[#64748B]">
                        Inactive
                      </span>
                    )}
                  </span>
                  <span className="shrink-0 text-[13px] font-semibold tabular-nums text-[#14213D]">
                    {department.doctor_count.toLocaleString()}
                  </span>
                </div>
                <div className="mt-1.5 h-2 w-full overflow-hidden rounded-full bg-slate-100">
                  <div
                    aria-hidden="true"
                    style={{ width: `${widthPct}%`, animationDelay: `${index * 60}ms` }}
                    className="mc-bar-grow-x h-full rounded-full bg-gradient-to-r from-teal-600 to-teal-400"
                  />
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </DashboardCard>
  );
}
