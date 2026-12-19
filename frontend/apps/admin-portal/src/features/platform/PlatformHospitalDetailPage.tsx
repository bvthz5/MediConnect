import { StatePanel, StatusBadge } from "@mediconnect/ui";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  extractPlatformError,
  fetchPlatformHospitalDetail,
  platformKeys,
  setPlatformHospitalActive,
  suspendPlatformHospital,
} from "./platformApi";

type DetailTab =
  | "overview"
  | "configuration"
  | "administrators"
  | "departments"
  | "specializations"
  | "audit";

export function PlatformHospitalDetailPage() {
  const { hospitalId } = useParams<{ hospitalId: string }>();
  const numericId = Number(hospitalId);
  const queryClient = useQueryClient();
  const [tab, setTab] = useState<DetailTab>("overview");
  const [banner, setBanner] = useState<{ kind: "success" | "error"; message: string } | null>(null);

  const query = useQuery({
    queryKey: platformKeys.hospitalDetail(numericId),
    queryFn: () => fetchPlatformHospitalDetail(numericId),
    enabled: Number.isInteger(numericId) && numericId > 0,
  });

  const statusMutation = useMutation({
    mutationFn: (action: "activate" | "deactivate" | "suspend") =>
      action === "suspend"
        ? suspendPlatformHospital(numericId)
        : setPlatformHospitalActive(numericId, action === "activate"),
    onSuccess: async (updated) => {
      await queryClient.invalidateQueries({ queryKey: platformKeys.hospitalDetail(numericId) });
      await queryClient.invalidateQueries({ queryKey: platformKeys.hospitalsAll });
      setBanner({
        kind: "success",
        message: `Hospital status updated to ${updated.hospital_status}.`,
      });
    },
    onError: (err) => {
      setBanner({
        kind: "error",
        message: extractPlatformError(err, "Unable to update hospital status."),
      });
    },
  });

  if (query.isLoading) {
    return (
      <StatePanel
        variant="loading"
        title="Loading Hospital"
        description="Fetching hospital metadata..."
      />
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
  const configEntries = Object.entries(h.configuration_summary);

  const tabs: { id: DetailTab; label: string }[] = [
    { id: "overview", label: "Overview" },
    { id: "configuration", label: `Configuration (${configEntries.length})` },
    { id: "administrators", label: `Admins (${h.administrators.length})` },
    { id: "departments", label: `Departments (${h.department_count})` },
    { id: "specializations", label: `Specializations (${h.specialization_count})` },
    { id: "audit", label: `Audit History (${h.audit_history.length})` },
  ];

  return (
    <div className="space-y-6">
      {banner && (
        <div
          role="status"
          className={`flex items-center justify-between rounded-xl border px-4 py-3 text-sm ${
            banner.kind === "success"
              ? "border-emerald-200 bg-emerald-50 text-emerald-900"
              : "border-rose-200 bg-rose-50 text-rose-900"
          }`}
        >
          <span>{banner.message}</span>
          <button type="button" onClick={() => setBanner(null)} className="text-xs underline">
            Dismiss
          </button>
        </div>
      )}

      <div className="flex flex-wrap items-start justify-between gap-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <div>
          <Link
            to="/platform/hospitals"
            className="text-xs font-medium text-indigo-700 hover:underline"
          >
            ← Back to Hospitals
          </Link>
          <div className="mt-1 flex items-center gap-3">
            <h2 className="text-2xl font-semibold text-slate-900">{h.hospital_name}</h2>
            <StatusBadge tone={h.hospital_status === "Active" ? "success" : "neutral"}>
              {h.hospital_status}
            </StatusBadge>
          </div>
          <p className="mt-1 text-sm text-slate-600">
            Code: <span className="font-mono">{h.hospital_code}</span> · Reg:{" "}
            {h.registration_number}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {h.hospital_status !== "Active" && (
            <button
              type="button"
              onClick={() => statusMutation.mutate("activate")}
              className="rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-emerald-700"
            >
              Activate
            </button>
          )}
          {h.hospital_status !== "Suspended" && (
            <button
              type="button"
              onClick={() => statusMutation.mutate("suspend")}
              className="rounded-lg bg-rose-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-rose-700"
            >
              Suspend
            </button>
          )}
          {h.hospital_status === "Active" && (
            <button
              type="button"
              onClick={() => statusMutation.mutate("deactivate")}
              className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              Deactivate
            </button>
          )}
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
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
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <p className="text-xs font-medium uppercase text-slate-500">Affiliated Doctors</p>
          <p className="mt-1 text-2xl font-semibold text-slate-900">{h.doctor_count}</p>
        </div>
      </div>

      <div className="flex flex-wrap gap-2 border-b border-slate-200 pb-2">
        {tabs.map((item) => (
          <button
            key={item.id}
            type="button"
            onClick={() => setTab(item.id)}
            className={`rounded-lg px-3 py-1.5 text-xs font-medium ${
              tab === item.id
                ? "bg-indigo-600 text-white"
                : "bg-white text-slate-700 hover:bg-slate-100"
            }`}
          >
            {item.label}
          </button>
        ))}
      </div>

      {tab === "overview" && (
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h3 className="text-sm font-semibold text-slate-900">Tenant Metadata</h3>
          <dl className="mt-4 grid grid-cols-1 gap-4 text-sm sm:grid-cols-2">
            <div>
              <dt className="text-xs uppercase text-slate-500">Hospital ID</dt>
              <dd className="font-mono text-slate-900">{h.hospital_id}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase text-slate-500">Registration Number</dt>
              <dd className="text-slate-900">{h.registration_number}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase text-slate-500">Created At</dt>
              <dd className="text-slate-900">{new Date(h.created_at).toLocaleString()}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase text-slate-500">Updated At</dt>
              <dd className="text-slate-900">{new Date(h.updated_at).toLocaleString()}</dd>
            </div>
          </dl>
        </div>
      )}

      {tab === "configuration" && (
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h3 className="text-sm font-semibold text-slate-900">Hospital Configuration</h3>
          {configEntries.length === 0 ? (
            <p className="mt-3 text-sm text-slate-500">
              No custom configuration keys recorded for this hospital yet.
            </p>
          ) : (
            <div className="mt-4 divide-y divide-slate-100">
              {configEntries.map(([key, value]) => (
                <div key={key} className="flex items-center justify-between py-2.5 text-sm">
                  <span className="font-mono text-xs text-slate-600">{key}</span>
                  <span className="font-medium text-slate-900">{value}</span>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {tab === "administrators" && (
        <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
          {h.administrators.length === 0 ? (
            <p className="p-5 text-sm text-slate-500">No HospitalAdmins assigned yet.</p>
          ) : (
            <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
              <thead className="bg-slate-50 text-xs uppercase text-slate-600">
                <tr>
                  <th className="px-4 py-3">Admin</th>
                  <th className="px-4 py-3">Email</th>
                  <th className="px-4 py-3">Invitation</th>
                  <th className="px-4 py-3">Membership</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {h.administrators.map((a) => (
                  <tr key={a.membership_id}>
                    <td className="px-4 py-3 font-medium text-slate-900">{a.display_name}</td>
                    <td className="px-4 py-3 text-slate-600">{a.email}</td>
                    <td className="px-4 py-3">{a.invitation_status}</td>
                    <td className="px-4 py-3">{a.is_active ? "Active" : "Inactive"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}

      {tab === "departments" && (
        <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
          {h.departments.length === 0 ? (
            <p className="p-5 text-sm text-slate-500">No departments configured.</p>
          ) : (
            <div className="divide-y divide-slate-100">
              {h.departments.map((d) => (
                <div key={d.department_id} className="flex items-center justify-between px-5 py-3 text-sm">
                  <div>
                    <p className="font-medium text-slate-900">{d.department_name}</p>
                    {d.description ? <p className="text-xs text-slate-500">{d.description}</p> : null}
                  </div>
                  <StatusBadge tone={d.is_active ? "success" : "neutral"}>
                    {d.is_active ? "Active" : "Inactive"}
                  </StatusBadge>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {tab === "specializations" && (
        <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
          {h.specializations.length === 0 ? (
            <p className="p-5 text-sm text-slate-500">No specializations linked.</p>
          ) : (
            <div className="divide-y divide-slate-100">
              {h.specializations.map((s) => (
                <div
                  key={s.specialization_id}
                  className="flex items-center justify-between px-5 py-3 text-sm"
                >
                  <span className="font-medium text-slate-900">{s.specialization_name}</span>
                  <StatusBadge tone={s.is_active ? "success" : "neutral"}>
                    {s.is_active ? "Active" : "Inactive"}
                  </StatusBadge>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {tab === "audit" && (
        <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
          {h.audit_history.length === 0 ? (
            <p className="p-5 text-sm text-slate-500">No audit events for this hospital.</p>
          ) : (
            <div className="divide-y divide-slate-100">
              {h.audit_history.map((ev) => (
                <div key={ev.audit_event_id} className="px-5 py-3 text-sm">
                  <div className="flex items-center justify-between">
                    <span className="font-medium text-slate-900">{ev.event_type}</span>
                    <span className="text-xs text-slate-400">
                      {new Date(ev.occurred_at).toLocaleString()}
                    </span>
                  </div>
                  <p className="mt-0.5 text-xs text-slate-600">{ev.event_summary}</p>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
