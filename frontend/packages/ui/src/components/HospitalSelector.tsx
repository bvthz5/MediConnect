import { useId } from "react";
import { useTenantContext } from "../tenant/TenantContext";

export interface HospitalSelectorProps {
  className?: string;
}

export function HospitalSelector({ className = "" }: HospitalSelectorProps) {
  const selectId = useId();
  const { authorizedHospitals, selectedHospitalId, selectedHospital, selectHospital } =
    useTenantContext();

  if (authorizedHospitals.length === 0) {
    return null;
  }

  if (authorizedHospitals.length === 1 && selectedHospital) {
    return (
      <div
        className={`inline-flex items-center gap-2 rounded-lg border border-teal-200 bg-teal-50/70 px-2.5 py-1 text-xs font-medium text-teal-900 ${className}`}
        data-testid="active-hospital-badge"
      >
        <span className="h-2 w-2 rounded-full bg-teal-600" aria-hidden="true" />
        <span>{selectedHospital.hospital_name}</span>
        <span className="font-mono text-[11px] text-teal-700">
          ({selectedHospital.hospital_code})
        </span>
      </div>
    );
  }

  return (
    <label
      htmlFor={selectId}
      className={`inline-flex items-center gap-2 text-xs text-slate-700 ${className}`}
    >
      <span className="font-medium text-slate-600">Hospital:</span>
      <select
        id={selectId}
        name="active_hospital_id"
        aria-label="Active Hospital"
        value={selectedHospitalId ?? ""}
        onChange={(event) => {
          const parsed = Number(event.target.value);
          if (Number.isInteger(parsed) && parsed > 0) {
            selectHospital(parsed);
          }
        }}
        className="rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-900 shadow-sm focus:border-teal-600 focus:outline-none focus:ring-2 focus:ring-teal-500/30"
      >
        <option value="" disabled>
          Select a hospital...
        </option>
        {authorizedHospitals.map((hospital) => (
          <option key={hospital.hospital_id} value={hospital.hospital_id}>
            {hospital.hospital_name} ({hospital.hospital_code})
          </option>
        ))}
      </select>
    </label>
  );
}
