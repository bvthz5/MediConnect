import type { AuditLogItem } from "@mediconnect/shared-types";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import { AdminIcon } from "../../components/AdminIcon";
import {
  DetailDrawer,
  EmptyState,
  ErrorState,
  FilterBar,
  formatDateTime,
  formatNumber,
  PageHeader,
  PaginationBar,
  SemanticBadge,
  TableSkeleton,
} from "./components/PlatformPrimitives";
import { useToast } from "./components/ToastProvider";
import {
  extractPlatformError,
  fetchPlatformAuditLogs,
  fetchPlatformHospitals,
  platformKeys,
} from "./platformApi";

export function PlatformAuditLogsPage() {
  const { pushToast } = useToast();
  const [searchParams] = useSearchParams();

  const [search, setSearch] = useState("");
  const [eventType, setEventType] = useState("");
  const [entityName, setEntityName] = useState("");
  const [hospitalId, setHospitalId] = useState(searchParams.get("hospital_id") ?? "");
  const [outcome, setOutcome] = useState(searchParams.get("outcome") ?? "");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [sortDir, setSortDir] = useState<"desc" | "asc">("desc");
  const [page, setPage] = useState(1);
  const [selectedEvent, setSelectedEvent] = useState<AuditLogItem | null>(null);

  const hospitalsQuery = useQuery({
    queryKey: platformKeys.hospitals({ page: "1", page_size: "100", sort_by: "hospital_name", sort_dir: "asc" }),
    queryFn: () =>
      fetchPlatformHospitals({ page: "1", page_size: "100", sort_by: "hospital_name", sort_dir: "asc" }),
  });

  const params: Record<string, string> = {
    page: String(page),
    page_size: "20",
    sort_dir: sortDir,
  };
  if (search.trim()) params.search = search.trim();
  if (eventType) params.event_type = eventType;
  if (entityName) params.entity_name = entityName;
  if (hospitalId) params.hospital_id = hospitalId;
  if (outcome) params.outcome = outcome;
  if (dateFrom) params.date_from = `${dateFrom}T00:00:00Z`;
  if (dateTo) params.date_to = `${dateTo}T23:59:59Z`;

  const query = useQuery({
    queryKey: platformKeys.auditLogs(params),
    queryFn: () => fetchPlatformAuditLogs(params),
  });

  const data = query.data;
  const hospitals = hospitalsQuery.data?.items ?? [];
  const hasFilters = Boolean(
    search.trim() || eventType || entityName || hospitalId || outcome || dateFrom || dateTo,
  );

  const exportCsv = () => {
    if (!data) return;
    const escape = (val: string) => `"${val.replace(/"/g, '""')}"`;
    const rows = [
      "AuditEventID,OccurredAt,Outcome,EventType,EntityName,EntityID,HospitalID,HospitalCode,ActorUserID,ActorName,CorrelationID,Summary",
      ...data.items.map((item) =>
        [
          item.audit_event_id,
          item.occurred_at,
          item.outcome ?? "Success",
          escape(item.event_type),
          escape(item.entity_name),
          escape(item.entity_id ?? ""),
          item.hospital_id ?? "",
          escape(item.hospital_code ?? "GLOBAL"),
          item.actor_user_id ?? "",
          escape(item.actor_display_name ?? "System"),
          escape(item.correlation_id ?? ""),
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
    pushToast({
      tone: "success",
      title: "Audit log CSV exported",
      description: `Exported ${data.items.length} immutable audit records.`,
    });
  };

  const exportJson = () => {
    if (!data) return;
    const blob = new Blob([JSON.stringify(data.items, null, 2)], {
      type: "application/json;charset=utf-8;",
    });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `mediconnect-audit-logs-page-${data.page}.json`;
    link.click();
    URL.revokeObjectURL(url);
    pushToast({
      tone: "success",
      title: "Audit log JSON exported",
      description: `Exported ${data.items.length} immutable audit records.`,
    });
  };

  const copyCorrelation = async (value: string) => {
    try {
      await navigator.clipboard.writeText(value);
      pushToast({ tone: "info", title: "Correlation ID copied" });
    } catch {
      pushToast({ tone: "warning", title: "Unable to copy to clipboard" });
    }
  };

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Security & Compliance Investigation"
        title="Audit & Security Logs"
        description="Append-only security, access control, lifecycle, and clinical administration audit trail. Records cannot be edited or deleted."
        meta={
          data ? (
            <span className="rounded-md bg-slate-100 px-2 py-0.5 text-xs font-semibold tabular-nums text-slate-700">
              {formatNumber(data.total)} events
            </span>
          ) : null
        }
        actions={
          <>
            <button
              type="button"
              onClick={() => void query.refetch()}
              className="inline-flex items-center gap-1.5 rounded-md border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              <AdminIcon name="refresh" className="h-3.5 w-3.5" />
              Refresh
            </button>
            <button
              type="button"
              disabled={!data || data.items.length === 0}
              onClick={exportJson}
              className="inline-flex items-center gap-1.5 rounded-md border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-45"
            >
              <AdminIcon name="download" className="h-3.5 w-3.5" />
              JSON
            </button>
            <button
              type="button"
              disabled={!data || data.items.length === 0}
              onClick={exportCsv}
              className="inline-flex items-center gap-1.5 rounded-md bg-indigo-700 px-3.5 py-1.5 text-xs font-semibold text-white shadow-xs hover:bg-indigo-800 disabled:opacity-45"
            >
              <AdminIcon name="download" className="h-3.5 w-3.5" />
              Export CSV
            </button>
          </>
        }
      />

      <FilterBar
        searchValue={search}
        onSearchChange={(val) => {
          setSearch(val);
          setPage(1);
        }}
        searchLabel="Search audit logs"
        searchPlaceholder="Search by event type, actor name/email, entity, or summary..."
        hasActiveFilters={hasFilters}
        onReset={() => {
          setSearch("");
          setEventType("");
          setEntityName("");
          setHospitalId("");
          setOutcome("");
          setDateFrom("");
          setDateTo("");
          setPage(1);
        }}
      >
        <select
          aria-label="Filter by outcome"
          value={outcome}
          onChange={(e) => {
            setOutcome(e.target.value);
            setPage(1);
          }}
          className="rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700"
        >
          <option value="">All outcomes</option>
          <option value="Success">Success</option>
          <option value="Denied">Denied</option>
          <option value="Failure">Failure</option>
        </select>

        <select
          aria-label="Filter by event type"
          value={eventType}
          onChange={(e) => {
            setEventType(e.target.value);
            setPage(1);
          }}
          className="max-w-[180px] rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700"
        >
          <option value="">All event types</option>
          {(data?.available_event_types ?? []).map((et) => (
            <option key={et} value={et}>
              {et}
            </option>
          ))}
        </select>

        <select
          aria-label="Filter by entity"
          value={entityName}
          onChange={(e) => {
            setEntityName(e.target.value);
            setPage(1);
          }}
          className="rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700"
        >
          <option value="">All entities</option>
          {(data?.available_entity_names?.length
            ? data.available_entity_names
            : ["Hospital", "HospitalMembership", "UserAccount", "UserRole", "Department", "Doctor", "Specialization"]
          ).map((ent) => (
            <option key={ent} value={ent}>
              {ent}
            </option>
          ))}
        </select>

        <select
          aria-label="Filter by hospital scope"
          value={hospitalId}
          onChange={(e) => {
            setHospitalId(e.target.value);
            setPage(1);
          }}
          className="max-w-[180px] rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700"
        >
          <option value="">All scopes</option>
          {hospitals.map((h) => (
            <option key={h.hospital_id} value={String(h.hospital_id)}>
              {h.hospital_name}
            </option>
          ))}
        </select>

        <input
          type="date"
          aria-label="Date from"
          value={dateFrom}
          onChange={(e) => {
            setDateFrom(e.target.value);
            setPage(1);
          }}
          className="rounded-md border border-slate-200 bg-white px-2 py-1.5 text-xs text-slate-700"
        />
        <input
          type="date"
          aria-label="Date to"
          value={dateTo}
          onChange={(e) => {
            setDateTo(e.target.value);
            setPage(1);
          }}
          className="rounded-md border border-slate-200 bg-white px-2 py-1.5 text-xs text-slate-700"
        />

        <button
          type="button"
          onClick={() => setSortDir((d) => (d === "desc" ? "asc" : "desc"))}
          className="rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
        >
          {sortDir === "desc" ? "↓ Newest" : "↑ Oldest"}
        </button>
      </FilterBar>

      {query.isLoading ? (
        <TableSkeleton rows={8} cols={6} />
      ) : query.isError ? (
        <ErrorState
          title="Unable to load audit logs"
          description={extractPlatformError(query.error, "Failed to retrieve audit events.")}
          onRetry={() => void query.refetch()}
        />
      ) : !data || data.items.length === 0 ? (
        <EmptyState
          icon="shieldCheck"
          title="No matching audit events"
          description="Try broadening your search, date range, or scope filters."
        />
      ) : (
        <div className="overflow-hidden rounded-lg border border-slate-200/90 bg-white shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
              <thead className="bg-slate-50/90 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                <tr>
                  <th className="px-4 py-3">Timestamp</th>
                  <th className="px-4 py-3">Outcome</th>
                  <th className="px-4 py-3">Event Type</th>
                  <th className="px-4 py-3">Actor</th>
                  <th className="px-4 py-3">Target &amp; Scope</th>
                  <th className="px-4 py-3">Summary</th>
                  <th className="px-4 py-3 text-right">Details</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data.items.map((item) => (
                  <tr key={item.audit_event_id} className="transition-colors hover:bg-slate-50/70">
                    <td className="whitespace-nowrap px-4 py-3 tabular-nums text-slate-500">
                      {formatDateTime(item.occurred_at)}
                    </td>
                    <td className="px-4 py-3">
                      <SemanticBadge>{item.outcome ?? "Success"}</SemanticBadge>
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 font-semibold text-slate-900">
                      {item.event_type}
                    </td>
                    <td className="px-4 py-3">
                      <p className="font-medium text-slate-800">
                        {item.actor_display_name ??
                          (item.actor_user_id ? `User #${item.actor_user_id}` : "System")}
                      </p>
                      {item.actor_email && (
                        <p className="text-[11px] text-slate-400">{item.actor_email}</p>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      <p className="font-medium text-slate-800">
                        {item.entity_name} {item.entity_id ? `#${item.entity_id}` : ""}
                      </p>
                      <p className="text-[11px] text-slate-500">
                        {item.hospital_name
                          ? `${item.hospital_name} (${item.hospital_code})`
                          : item.hospital_id
                            ? `Hospital #${item.hospital_id}`
                            : "Platform Global"}
                      </p>
                    </td>
                    <td className="max-w-md px-4 py-3 text-slate-700">
                      <p className="line-clamp-2">{item.event_summary}</p>
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 text-right">
                      <button
                        type="button"
                        onClick={() => setSelectedEvent(item)}
                        className="rounded-md px-2 py-1 text-xs font-semibold text-indigo-700 hover:bg-indigo-50"
                      >
                        Inspect
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <PaginationBar
            page={data.page}
            totalPages={data.total_pages}
            total={data.total}
            pageSize={data.page_size}
            onPageChange={setPage}
          />
        </div>
      )}

      {/* Event Inspector Slide-Over Drawer */}
      <DetailDrawer
        open={selectedEvent !== null}
        title={selectedEvent ? `Audit Event #${selectedEvent.audit_event_id}` : ""}
        subtitle={selectedEvent?.event_type}
        badge={
          selectedEvent ? (
            <SemanticBadge>{selectedEvent.outcome ?? "Success"}</SemanticBadge>
          ) : undefined
        }
        onClose={() => setSelectedEvent(null)}
      >
        {selectedEvent && (
          <div className="space-y-4 text-xs">
            <dl className="grid grid-cols-1 gap-3 rounded-lg border border-slate-200 bg-slate-50/70 p-4 sm:grid-cols-2">
              <div>
                <dt className="text-slate-500">Occurred At</dt>
                <dd className="mt-0.5 font-semibold tabular-nums text-slate-900">
                  {formatDateTime(selectedEvent.occurred_at)}
                </dd>
              </div>
              <div>
                <dt className="text-slate-500">Outcome</dt>
                <dd className="mt-0.5">
                  <SemanticBadge>{selectedEvent.outcome ?? "Success"}</SemanticBadge>
                </dd>
              </div>
              <div>
                <dt className="text-slate-500">Actor</dt>
                <dd className="mt-0.5 font-semibold text-slate-900">
                  {selectedEvent.actor_display_name ??
                    (selectedEvent.actor_user_id ? `User #${selectedEvent.actor_user_id}` : "System")}
                </dd>
                {selectedEvent.actor_email && (
                  <p className="text-[11px] text-slate-500">{selectedEvent.actor_email}</p>
                )}
              </div>
              <div>
                <dt className="text-slate-500">Target Entity</dt>
                <dd className="mt-0.5 font-semibold text-slate-900">
                  {selectedEvent.entity_name}{" "}
                  {selectedEvent.entity_id ? `#${selectedEvent.entity_id}` : ""}
                </dd>
              </div>
              <div>
                <dt className="text-slate-500">Hospital Scope</dt>
                <dd className="mt-0.5 font-medium text-slate-900">
                  {selectedEvent.hospital_name
                    ? `${selectedEvent.hospital_name} (${selectedEvent.hospital_code})`
                    : selectedEvent.hospital_id
                      ? `Hospital #${selectedEvent.hospital_id}`
                      : "Platform Global"}
                </dd>
              </div>
              <div>
                <dt className="text-slate-500">Correlation ID</dt>
                <dd className="mt-0.5 flex items-center gap-1.5">
                  <span className="break-all font-mono text-[11px] text-slate-800">
                    {selectedEvent.correlation_id ?? "—"}
                  </span>
                  {selectedEvent.correlation_id && (
                    <button
                      type="button"
                      aria-label="Copy correlation ID"
                      onClick={() => void copyCorrelation(selectedEvent.correlation_id!)}
                      className="rounded p-1 text-slate-400 hover:bg-slate-200 hover:text-slate-700"
                    >
                      <AdminIcon name="copy" className="h-3.5 w-3.5" />
                    </button>
                  )}
                </dd>
              </div>
            </dl>

            <section className="rounded-lg border border-slate-200 bg-white p-4">
              <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                Recorded Summary
              </p>
              <p className="mt-2 text-sm leading-relaxed text-slate-800">
                {selectedEvent.event_summary}
              </p>
            </section>

            <div className="rounded-lg border border-slate-200 bg-slate-50 px-3.5 py-2.5 text-[11px] text-slate-600">
              Append-only compliance record: audit logs are immutable and sanitized so access
              tokens, passwords, and client secrets are never stored or displayed.
            </div>
          </div>
        )}
      </DetailDrawer>
    </div>
  );
}
