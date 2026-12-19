import { StatePanel, StatusBadge } from "@mediconnect/ui";
import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import { extractPlatformError, fetchPlatformHospitalDetail, platformKeys } from "./platformApi";

export function PlatformHospitalDetailPage() {
  const { hospitalId } = useParams<{ hospitalId: string }>();
  const numericId = Number(hospitalId);

  const query = useQuery({
    queryKey: platformKeys.hospitalDetail(numericId),
    queryFn: () => fetchPlatformHospitalDetail(numericId),
    enabled: Number.isInteger(numericId) && numericId > 0,
  });

  if (query.isLoading) {
    return (
      <StatePanel variant="loading" title="Loading Hospital" description="Fetching hospital metadata..." />
    );
  }
  if (query.isError || !query.data) {
    return (
      <StatePanel
        variant="error"
        title="Unable to load hospital"
        description={extractPlatformError(query.error, "Hospital not found.")}
      />
    );
  }

  const h = query.data;

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <Link to="/platform/hospitals" className="text-xs font-medium text-indigo-700 hover:underline">
            ← Back to Hospitals
          </Link>
          <h2 className="mt-1 text-2xl font-semibold text-slate-900">{h.hospital_name}</h2>
          <p className="text-sm text-slate-600">
            Code: <span className="font-mono">{h.hospital_code}</span> · Reg: {h.registration_number}
          </p>
        </div>
        <StatusBadge tone={h.hospital_status === "Active" ? "success" : "neutral"}>
          {h.hospital_status}
        </StatusBadge>
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <p className="text-xs font-medium uppercase text-slate-500">Active Hospital Admins</p>
          <p className="mt-1 text-2xl font-semibold text-indigo-700">{h.active_admin_count}</p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <p className="text-xs font-medium uppercase text-slate-500">Departments</p>
          <p className="mt-1 text-2xl font-semibold text-slate-900">{h.department_count}</p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <p className="text-xs font-medium uppercase text-slate-500">Specializations</p>
          <p className="mt-1 text-2xl font-semibold text-slate-900">{h.specialization_count}</p>
        </div>
      </div>
    </div>
  );
}
