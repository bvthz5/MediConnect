import type { AuditLogItem } from "@mediconnect/shared-types";
import { StatePanel, StatusBadge } from "@mediconnect/ui";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { extractPlatformError, fetchPlatformAuditLogs, platformKeys } from "./platformApi";

export function PlatformAuditLogsPage() {
  const [search, setSearch] = useState("");
  const [entityName, setEntityName] = useState("");
  const [sortDir, setSortDir] = useState<"desc" | "asc">("desc");
  const [page, setPage] = useState(1);
  const [selectedEvent, setSelectedEvent] = useState<AuditLogItem | null>(null);

  const params: Record<string, string> = {
    page: String(page),
    page_size: "20",
    sort_dir: sortDir,
  };
  if (search.trim()) params.search = search.trim();
  if (entityName) params.entity_name = entityName;

  const query = useQuery({
    queryKey: platformKeys.auditLogs(params),
    queryFn: () => fetchPlatformAuditLogs(params),
  });

  const data = query.data;

  const exportCsv = () => {
    if (!data) return;
    const escape = (val: string) => `"${val.replace(/"/g, '""')}"`;
    const rows = [
      "AuditEventID,OccurredAt,EventType,EntityName,EntityID,HospitalID,ActorUserID,Summary",
      ...data.items.map((item) =>
        [
          item.audit_event_id,
          item.occurred_at,
          escape(item.event_type),
          escape(item.entity_name),
          escape(item.entity_id ?? ""),
          item.hospital_id ?? "",
          item.actor_user_id ?? "",
          escape(item.event_summary),
        ].join(","),
      ),
    ];
    const blob = new Blob([rows.join("\n")], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `mediconnect-audit-logs-page-${data.page}.csv`;
    link.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-semibold text-slate-900">Platform Audit Trail</h2>
          <p className="mt-1 text-sm text-slate-600">
            Append-only security and administrative audit events across MediConnect.
          </p>
        </div>
        <button
          type="button"
          disabled={!data || data.items.length === 0}
          onClick={exportCsv}
          className="rounded-lg bg-slate-900 px-3.5 py-2 text-xs font-medium text-white hover:bg-slate-800 disabled:opacity-50"
        >
          Export CSV
        </button>
      </div>

      <div className="flex flex-wrap gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <input
          type="search"
          aria-label="Search platform audit logs"
          value={search}
          onChange={(e) => {
            setSearch(e.target.value);
            setPage(1);
          }}
          placeholder="Search by event type, entity, or summary..."
          className="min-w-[220px] flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm"
        />
        <select
          aria-label="Filter audit logs by entity"
          value={entityName}
          onChange={(e) => {
            setEntityName(e.target.value);
            setPage(1);
          }}
          className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
        >
          <option value="">All entities</option>
          <option value="Hospital">Hospital</option>
          <option value="HospitalMembership">HospitalMembership</option>
          <option value="UserAccount">UserAccount</option>
          <option value="Specialization">Specialization</option>
        </select>
        <button
          type="button"
          onClick={() => setSortDir((d) => (d === "desc" ? "asc" : "desc"))}
          className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
        >
          {sortDir === "desc" ? "↓ Newest first" : "↑ Oldest first"}
        </button>
      </div>

      {query.isLoading ? (
        <StatePanel
          variant="loading"
          title="Loading audit logs"
          description="Fetching audit events..."
        />
      ) : query.isError ? (
        <StatePanel
          variant="error"
          title="Unable to load audit logs"
          description={extractPlatformError(query.error, "Failed to load audit logs.")}
        />
      ) : !data || data.items.length === 0 ? (
        <StatePanel
          variant="empty"
          title="No audit events"
          description="No matching audit records."
        />
      ) : (
        <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
              <thead className="bg-slate-50 text-xs font-semibold uppercase text-slate-600">
                <tr>
                  <th className="px-4 py-3">Timestamp (UTC)</th>
                  <th className="px-4 py-3">Event</th>
                  <th className="px-4 py-3">Entity</th>
                  <th className="px-4 py-3">Hospital</th>
                  <th className="px-4 py-3">Summary</th>
                  <th className="px-4 py-3 text-right">Inspect</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data.items.map((item) => (
                  <tr key={item.audit_event_id} className="hover:bg-slate-50/70">
                    <td className="whitespace-nowrap px-4 py-3 text-xs text-slate-500">
                      {new Date(item.occurred_at).toLocaleString()}
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge tone="info">{item.event_type}</StatusBadge>
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-600">
                      {item.entity_name} {item.entity_id ? `#${item.entity_id}` : ""}
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-600">
                      {item.hospital_id ? `Hospital #${item.hospital_id}` : "Global"}
                    </td>
                    <td className="px-4 py-3 text-slate-700">{item.event_summary}</td>
                    <td className="px-4 py-3 text-right">
                      <button
                        type="button"
                        onClick={() => setSelectedEvent(item)}
                        className="rounded px-2 py-1 text-xs font-medium text-indigo-700 hover:bg-indigo-50"
                      >
                        View
                      </button>
                    </td>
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

      {selectedEvent && (
        <div
          role="dialog"
          aria-modal="true"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4"
        >
          <div className="w-full max-w-lg rounded-xl bg-white p-6 shadow-xl">
            <div className="flex items-start justify-between">
              <h3 className="text-lg font-semibold text-slate-900">
                Audit Event #{selectedEvent.audit_event_id}
              </h3>
              <button
                type="button"
                onClick={() => setSelectedEvent(null)}
                className="rounded px-2 py-1 text-xs font-medium text-slate-600 hover:bg-slate-100"
              >
                Close
              </button>
            </div>
            <dl className="mt-4 grid grid-cols-2 gap-3 text-xs">
              <div>
                <dt className="text-slate-500">Event Type</dt>
                <dd className="font-semibold text-slate-900">{selectedEvent.event_type}</dd>
              </div>
              <div>
                <dt className="text-slate-500">Occurred At</dt>
                <dd className="text-slate-900">
                  {new Date(selectedEvent.occurred_at).toLocaleString()}
                </dd>
              </div>
              <div>
                <dt className="text-slate-500">Entity</dt>
                <dd className="text-slate-900">
                  {selectedEvent.entity_name} ({selectedEvent.entity_id ?? "—"})
                </dd>
              </div>
              <div>
                <dt className="text-slate-500">Scope / Actor</dt>
                <dd className="text-slate-900">
                  {selectedEvent.hospital_id ? `Hospital #${selectedEvent.hospital_id}` : "Global"}{" "}
                  · Actor #{selectedEvent.actor_user_id ?? "System"}
                </dd>
              </div>
            </dl>
            <div className="mt-4 rounded-lg bg-slate-50 p-3 text-sm text-slate-800">
              {selectedEvent.event_summary}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
