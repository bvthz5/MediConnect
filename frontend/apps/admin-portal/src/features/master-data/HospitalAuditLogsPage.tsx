import { StatePanel, StatusBadge, useTenantContext } from "@mediconnect/ui";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { adminApiClient } from "../../lib/api";
import { extractApiErrorMessage } from "./masterDataApi";

export function HospitalAuditLogsPage() {
  const { selectedHospitalId, selectedHospital } = useTenantContext();
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);

  const params: Record<string, string> = { page: String(page), page_size: "20" };
  if (search.trim()) params.search = search.trim();

  const query = useQuery({
    queryKey: ["admin", "hospital", selectedHospitalId, "audit-logs", params],
    queryFn: () => adminApiClient.listHospitalAuditLogs(params),
    enabled: selectedHospitalId !== null,
  });

  const data = query.data;

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-semibold text-slate-900">Hospital Audit Logs</h2>
        <p className="mt-1 text-sm text-slate-600">
          Administrative and configuration audit trail for{" "}
          <span className="font-medium text-slate-800">
            {selectedHospital?.hospital_name ?? "the active hospital"}
          </span>
          .
        </p>
      </div>

      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <input
          type="search"
          aria-label="Search hospital audit logs"
          value={search}
          onChange={(e) => {
            setSearch(e.target.value);
            setPage(1);
          }}
          placeholder="Search by event type, entity, or summary..."
          className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
        />
      </div>

      {query.isLoading ? (
        <StatePanel variant="loading" title="Loading audit logs" description="Fetching hospital events..." />
      ) : query.isError ? (
        <StatePanel
          variant="error"
          title="Unable to load audit logs"
          description={extractApiErrorMessage(query.error, "Failed to load hospital audit logs.")}
        />
      ) : !data || data.items.length === 0 ? (
        <StatePanel variant="empty" title="No audit events" description="No events recorded for this hospital." />
      ) : (
        <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
              <thead className="bg-slate-50 text-xs font-semibold uppercase text-slate-600">
                <tr>
                  <th className="px-4 py-3">Timestamp (UTC)</th>
                  <th className="px-4 py-3">Event</th>
                  <th className="px-4 py-3">Entity</th>
                  <th className="px-4 py-3">Summary</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data.items.map((item) => (
                  <tr key={item.audit_event_id}>
                    <td className="whitespace-nowrap px-4 py-3 text-xs text-slate-500">
                      {new Date(item.occurred_at).toLocaleString()}
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge tone="info">{item.event_type}</StatusBadge>
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-600">
                      {item.entity_name} {item.entity_id ? `#${item.entity_id}` : ""}
                    </td>
                    <td className="px-4 py-3 text-slate-700">{item.event_summary}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="flex items-center justify-between border-t border-slate-200 bg-slate-50 px-4 py-3 text-xs text-slate-600">
            <span>
              Page {data.page} of {data.total_pages} ({data.total} total)
            </span>
            <div className="flex gap-2">
              <button
                type="button"
                disabled={data.page <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                className="rounded border border-slate-300 bg-white px-2.5 py-1 disabled:opacity-50"
              >
                Previous
              </button>
              <button
                type="button"
                disabled={data.page >= data.total_pages}
                onClick={() => setPage((p) => p + 1)}
                className="rounded border border-slate-300 bg-white px-2.5 py-1 disabled:opacity-50"
              >
                Next
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
