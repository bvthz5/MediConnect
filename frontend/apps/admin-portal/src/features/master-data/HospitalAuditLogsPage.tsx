import type { AuditLogItem } from "@mediconnect/shared-types";
import { useTenantContext } from "@mediconnect/ui";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { AdminIcon } from "../../components/AdminIcon";
import { adminApiClient } from "../../lib/api";
import {
  DetailDrawer,
  EmptyState,
  ErrorState,
  FilterBar,
  formatDateTime,
  PageHeader,
  PaginationBar,
  SemanticBadge,
  TableSkeleton,
} from "../platform/components/PlatformPrimitives";
import { extractApiErrorMessage } from "./masterDataApi";

const PAGE_SIZE = 20;

export function HospitalAuditLogsPage() {
  const { selectedHospitalId, selectedHospital } = useTenantContext();
  const [search, setSearch] = useState("");
  const [eventType, setEventType] = useState("");
  const [entityName, setEntityName] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [page, setPage] = useState(1);
  const [selectedEvent, setSelectedEvent] = useState<AuditLogItem | null>(null);

  const params: Record<string, string> = {
    page: String(page),
    page_size: String(PAGE_SIZE),
  };
  if (search.trim()) params.search = search.trim();
  if (eventType) params.event_type = eventType;
  if (entityName) params.entity_name = entityName;
  if (dateFrom) params.date_from = dateFrom;
  if (dateTo) params.date_to = dateTo;

  const query = useQuery({
    queryKey: ["admin", "hospital", selectedHospitalId, "audit-logs", params],
    queryFn: () => adminApiClient.listHospitalAuditLogs(params),
    enabled: selectedHospitalId !== null,
  });

  const data = query.data;
  const availableEvents = data?.available_event_types ?? [];
  const availableEntities = data?.available_entity_names ?? [];
  const hasFilters = Boolean(search || eventType || entityName || dateFrom || dateTo);

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Governance & Compliance"
        title="Hospital Audit Logs"
        description={`Append-only administrative activity trail scoped strictly to ${selectedHospital?.hospital_name ?? "the active hospital"}.`}
        actions={
          <button
            type="button"
            onClick={() => void query.refetch()}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
          >
            <AdminIcon name="refresh" className="h-3.5 w-3.5" />
            Refresh
          </button>
        }
      />

      <div className="flex items-start gap-3 rounded-lg border border-teal-200/80 bg-teal-50/50 px-4 py-3 text-xs text-teal-950">
        <AdminIcon name="shieldCheck" className="mt-0.5 h-4 w-4 shrink-0 text-teal-700" />
        <div>
          <span className="font-semibold">Hospital-Scoped Immutable Audit Trail: </span>
          Only events recorded under{" "}
          <span className="font-semibold">
            {selectedHospital?.hospital_name ?? "this hospital"}
          </span>{" "}
          are displayed. Platform-wide SuperAdmin audit events and records belonging to other
          hospitals are strictly isolated on the server.
        </div>
      </div>

      <FilterBar
        searchValue={search}
        onSearchChange={(val) => {
          setSearch(val);
          setPage(1);
        }}
        searchPlaceholder="Search by event type, resource entity, or summary..."
        searchLabel="Search hospital audit logs"
        hasActiveFilters={hasFilters}
        onReset={() => {
          setSearch("");
          setEventType("");
          setEntityName("");
          setDateFrom("");
          setDateTo("");
          setPage(1);
        }}
      >
        <select
          id="audit-event-type-filter"
          name="event_type"
          aria-label="Filter by event type"
          value={eventType}
          onChange={(e) => {
            setEventType(e.target.value);
            setPage(1);
          }}
          className="rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-700"
        >
          <option value="">All event types</option>
          {availableEvents.map((ev) => (
            <option key={ev} value={ev}>
              {ev}
            </option>
          ))}
        </select>

        <select
          id="audit-entity-filter"
          name="entity_name"
          aria-label="Filter by entity"
          value={entityName}
          onChange={(e) => {
            setEntityName(e.target.value);
            setPage(1);
          }}
          className="rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-700"
        >
          <option value="">All resources</option>
          {availableEntities.map((ent) => (
            <option key={ent} value={ent}>
              {ent}
            </option>
          ))}
        </select>

        <input
          id="audit-date-from"
          name="date_from"
          type="date"
          aria-label="Audit date from"
          value={dateFrom}
          onChange={(e) => {
            setDateFrom(e.target.value);
            setPage(1);
          }}
          className="rounded-md border border-slate-200 bg-white px-2 py-1.5 text-xs text-slate-700"
        />
        <input
          id="audit-date-to"
          name="date_to"
          type="date"
          aria-label="Audit date to"
          value={dateTo}
          onChange={(e) => {
            setDateTo(e.target.value);
            setPage(1);
          }}
          className="rounded-md border border-slate-200 bg-white px-2 py-1.5 text-xs text-slate-700"
        />
      </FilterBar>

      {query.isLoading ? (
        <TableSkeleton rows={6} cols={5} />
      ) : query.isError ? (
        <ErrorState
          title="Unable to load audit logs"
          description={extractApiErrorMessage(query.error, "Failed to load hospital audit logs.")}
          onRetry={() => void query.refetch()}
        />
      ) : !data || data.items.length === 0 ? (
        <EmptyState
          icon="shieldCheck"
          title="No audit events"
          description={
            hasFilters
              ? "No hospital audit events match the active search or date filters."
              : "No administrative events have been recorded for this hospital yet."
          }
        />
      ) : (
        <div className="overflow-hidden rounded-lg border border-slate-200/90 bg-white shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
              <thead className="bg-slate-50/80 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                <tr>
                  <th className="px-4 py-3">Timestamp (UTC)</th>
                  <th className="px-4 py-3">Actor</th>
                  <th className="px-4 py-3">Event</th>
                  <th className="px-4 py-3">Resource</th>
                  <th className="px-4 py-3">Summary</th>
                  <th className="px-4 py-3 text-right">Inspect</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data.items.map((item) => (
                  <tr key={item.audit_event_id} className="hover:bg-teal-50/25">
                    <td className="whitespace-nowrap px-4 py-3 text-xs tabular-nums text-slate-500">
                      {formatDateTime(item.occurred_at)}
                    </td>
                    <td className="px-4 py-3 text-xs">
                      <p className="font-medium text-slate-800">
                        {item.actor_display_name ??
                          (item.actor_user_id ? `User #${item.actor_user_id}` : "System")}
                      </p>
                      {item.actor_email && (
                        <p className="text-[11px] text-slate-500">{item.actor_email}</p>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      <SemanticBadge
                        tone={
                          item.outcome === "Denied" || item.outcome === "Failure"
                            ? "danger"
                            : "info"
                        }
                      >
                        {item.event_type}
                      </SemanticBadge>
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 font-mono text-xs text-slate-600">
                      {item.entity_name}
                      {item.entity_id ? ` #${item.entity_id}` : ""}
                    </td>
                    <td className="max-w-md truncate px-4 py-3 text-xs text-slate-700">
                      {item.event_summary}
                    </td>
                    <td className="px-4 py-3 text-right">
                      <button
                        type="button"
                        onClick={() => setSelectedEvent(item)}
                        className="rounded-md border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                      >
                        Details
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
            pageSize={PAGE_SIZE}
            onPageChange={setPage}
          />
        </div>
      )}

      <DetailDrawer
        open={selectedEvent !== null}
        title={selectedEvent?.event_type ?? "Audit Event"}
        subtitle={
          selectedEvent
            ? `Event #${selectedEvent.audit_event_id} · ${formatDateTime(selectedEvent.occurred_at)}`
            : undefined
        }
        badge={
          selectedEvent ? (
            <SemanticBadge
              tone={
                selectedEvent.outcome === "Denied" || selectedEvent.outcome === "Failure"
                  ? "danger"
                  : "success"
              }
            >
              {selectedEvent.outcome ?? "Success"}
            </SemanticBadge>
          ) : null
        }
        onClose={() => setSelectedEvent(null)}
      >
        {selectedEvent && (
          <div className="space-y-4 text-xs">
            <div className="rounded-lg border border-slate-200 bg-white p-4">
              <p className="font-semibold uppercase tracking-wider text-slate-500">Event Summary</p>
              <p className="mt-1.5 text-sm leading-relaxed text-slate-800">
                {selectedEvent.event_summary}
              </p>
            </div>
            <dl className="grid grid-cols-1 gap-3 rounded-lg border border-slate-200 bg-slate-50/70 p-4 sm:grid-cols-2">
              <div>
                <dt className="text-slate-500">Actor</dt>
                <dd className="mt-0.5 font-semibold text-slate-900">
                  {selectedEvent.actor_display_name ??
                    (selectedEvent.actor_user_id ? `User #${selectedEvent.actor_user_id}` : "System")}
                </dd>
                {selectedEvent.actor_email && (
                  <dd className="text-slate-500">{selectedEvent.actor_email}</dd>
                )}
              </div>
              <div>
                <dt className="text-slate-500">Resource</dt>
                <dd className="mt-0.5 font-mono font-semibold text-slate-900">
                  {selectedEvent.entity_name}
                  {selectedEvent.entity_id ? ` #${selectedEvent.entity_id}` : ""}
                </dd>
              </div>
              <div>
                <dt className="text-slate-500">Hospital Scope</dt>
                <dd className="mt-0.5 font-medium text-slate-900">
                  {selectedHospital?.hospital_name ?? `Hospital #${selectedEvent.hospital_id ?? "—"}`}
                </dd>
              </div>
              <div>
                <dt className="text-slate-500">Correlation ID</dt>
                <dd className="mt-0.5 break-all font-mono text-[11px] text-slate-700">
                  {selectedEvent.correlation_id ?? "—"}
                </dd>
              </div>
            </dl>
          </div>
        )}
      </DetailDrawer>
    </div>
  );
}
