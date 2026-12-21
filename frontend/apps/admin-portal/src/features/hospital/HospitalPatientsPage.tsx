import { ApiRequestError } from "@mediconnect/api-client";
import type { HospitalPatientSummary } from "@mediconnect/shared-types";
import { useTenantContext } from "@mediconnect/ui";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { AdminIcon } from "../../components/AdminIcon";
import {
  CardGridSkeleton,
  DetailDrawer,
  EmptyState,
  ErrorState,
  FilterBar,
  FormModal,
  formatDateTime,
  formatShortDate,
  KpiCard,
  PageHeader,
  PaginationBar,
  SemanticBadge,
  TableSkeleton,
} from "../platform/components/PlatformPrimitives";
import { useToast } from "../platform/components/ToastProvider";
import {
  fetchHospitalPatientDetail,
  fetchHospitalPatients,
  hospitalKeys,
  updateHospitalPatientEnrollment,
} from "./hospitalApi";

const PAGE_SIZE = 15;

function errMsg(err: unknown, fallback: string): string {
  if (err instanceof ApiRequestError) return err.message;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

export function HospitalPatientsPage() {
  const queryClient = useQueryClient();
  const { selectedHospitalId, selectedHospital } = useTenantContext();
  const { pushToast } = useToast();

  const [search, setSearch] = useState("");
  const [activeFilter, setActiveFilter] = useState("");
  const [page, setPage] = useState(1);

  const [detailPatientId, setDetailPatientId] = useState<number | null>(null);
  const [editTarget, setEditTarget] = useState<HospitalPatientSummary | null>(null);
  const [mrnDraft, setMrnDraft] = useState("");
  const [activeDraft, setActiveDraft] = useState(true);
  const [formError, setFormError] = useState<string | null>(null);

  const params: Record<string, string> = {
    page: String(page),
    page_size: String(PAGE_SIZE),
  };
  if (search.trim()) params.search = search.trim();
  if (activeFilter) params.is_active = activeFilter;

  const patientsQuery = useQuery({
    queryKey: hospitalKeys.patients(selectedHospitalId, params),
    queryFn: () => fetchHospitalPatients(params),
    enabled: selectedHospitalId !== null,
  });

  const detailQuery = useQuery({
    queryKey: hospitalKeys.patientDetail(selectedHospitalId, detailPatientId),
    queryFn: () => fetchHospitalPatientDetail(detailPatientId!),
    enabled: selectedHospitalId !== null && detailPatientId !== null,
  });

  const updateMutation = useMutation({
    mutationFn: (vars: { patientId: number; mrn: string | null; isActive: boolean }) =>
      updateHospitalPatientEnrollment(vars.patientId, {
        medical_record_number: vars.mrn,
        is_active: vars.isActive,
      }),
    onSuccess: async (updated) => {
      await queryClient.invalidateQueries({ queryKey: ["hospital", selectedHospitalId] });
      setEditTarget(null);
      pushToast({
        tone: "success",
        title: "Patient enrollment updated",
        description: `Updated MRN and status for ${updated.full_name}.`,
      });
    },
    onError: (err) => setFormError(errMsg(err, "Unable to update patient enrollment.")),
  });

  const openEditModal = (p: HospitalPatientSummary) => {
    setFormError(null);
    setEditTarget(p);
    setMrnDraft(p.medical_record_number ?? "");
    setActiveDraft(p.is_active);
  };

  const handleEditSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!editTarget) return;
    setFormError(null);
    updateMutation.mutate({
      patientId: editTarget.patient_id,
      mrn: mrnDraft.trim() || null,
      isActive: activeDraft,
    });
  };

  const items = patientsQuery.data?.items ?? [];
  const total = patientsQuery.data?.total ?? 0;
  const activeOnPage = items.filter((p) => p.is_active).length;
  const withMrnOnPage = items.filter((p) => Boolean(p.medical_record_number)).length;
  const withUpcomingOnPage = items.filter((p) => p.upcoming_appointments_count > 0).length;
  const hasFilters = Boolean(search || activeFilter);

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Patient Enrollment"
        title="Hospital Patients"
        description={`Hospital-enrolled patient directory and Medical Record Number (MRN) administration for ${selectedHospital?.hospital_name ?? "this hospital"}.`}
      />

      {/* Explicit PHI Privacy Safeguard Banner */}
      <div className="flex items-start gap-3 rounded-lg border border-teal-200/80 bg-teal-50/50 px-4 py-3 text-xs text-teal-950">
        <AdminIcon name="lock" className="mt-0.5 h-4 w-4 shrink-0 text-teal-700" />
        <div>
          <span className="font-semibold">Patient Privacy &amp; Least-Privilege Protection: </span>
          Only patients enrolled in <span className="font-semibold">{selectedHospital?.hospital_name ?? "this hospital"}</span> are visible.
          Restricted PII &amp; clinical PHI (National ID, phone numbers, consultation notes,
          prescriptions, and medical documents) are automatically excluded at the API layer.
        </div>
      </div>

      {patientsQuery.isLoading ? (
        <CardGridSkeleton count={4} />
      ) : (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <KpiCard label="Enrolled Patients" value={total} subtext="Matched in this hospital" icon="users" tone="teal" />
          <KpiCard label="Active (Page)" value={activeOnPage} subtext="Active hospital enrollments" icon="userCheck" tone="success" />
          <KpiCard label="MRN Assigned" value={withMrnOnPage} subtext="Patients with MRN on page" icon="shieldCheck" tone="teal" />
          <KpiCard label="Upcoming Visits" value={withUpcomingOnPage} subtext="Patients with booked visits" icon="calendarCheck" tone="neutral" />
        </div>
      )}

      <FilterBar
        searchValue={search}
        onSearchChange={(val) => {
          setSearch(val);
          setPage(1);
        }}
        searchPlaceholder="Search by patient name, MRN, or email..."
        searchLabel="Search hospital patients"
        hasActiveFilters={hasFilters}
        onReset={() => {
          setSearch("");
          setActiveFilter("");
          setPage(1);
        }}
      >
        <select
          id="patient-enrollment-filter"
          name="enrollment_status_filter"
          aria-label="Filter by enrollment status"
          value={activeFilter}
          onChange={(e) => {
            setActiveFilter(e.target.value);
            setPage(1);
          }}
          className="rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-700"
        >
          <option value="">All enrollments</option>
          <option value="true">Active only</option>
          <option value="false">Inactive only</option>
        </select>
      </FilterBar>

      {patientsQuery.isLoading ? (
        <TableSkeleton rows={6} cols={6} />
      ) : patientsQuery.isError ? (
        <ErrorState
          title="Unable to Load Hospital Patients"
          description={errMsg(patientsQuery.error, "Failed to load patient directory.")}
          onRetry={() => void patientsQuery.refetch()}
        />
      ) : items.length === 0 ? (
        <EmptyState
          icon="users"
          title={hasFilters ? "No patients match your search" : "No patients enrolled yet"}
          description={
            hasFilters
              ? "Try a different patient name, MRN, or enrollment filter."
              : "Patients enrolled in this hospital will appear here with privacy-scoped operational details."
          }
        />
      ) : (
        <div className="overflow-hidden rounded-lg border border-slate-200/90 bg-white shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
              <thead className="bg-slate-50/80 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                <tr>
                  <th className="px-4 py-3">Patient</th>
                  <th className="px-4 py-3">MRN</th>
                  <th className="px-4 py-3">Date of Birth</th>
                  <th className="px-4 py-3">Appointments</th>
                  <th className="px-4 py-3">Enrollment</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {items.map((p) => (
                  <tr key={p.hospital_patient_id} className="hover:bg-teal-50/25">
                    <td className="px-4 py-3">
                      <button
                        type="button"
                        onClick={() => setDetailPatientId(p.patient_id)}
                        className="text-left font-semibold text-slate-900 hover:text-teal-700 hover:underline"
                      >
                        {p.full_name}
                      </button>
                      {p.email && <p className="text-xs text-slate-500">{p.email}</p>}
                    </td>
                    <td className="px-4 py-3 font-mono text-xs text-slate-700">
                      {p.medical_record_number ?? <span className="text-slate-400">Unassigned</span>}
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-600">
                      {p.date_of_birth ? formatShortDate(p.date_of_birth) : "—"}
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-600">
                      <span className="font-semibold text-slate-900">{p.appointment_count}</span> total
                      {p.upcoming_appointments_count > 0 && (
                        <span className="ml-1.5 rounded bg-teal-50 px-1.5 py-0.5 text-[10px] font-semibold text-teal-800">
                          {p.upcoming_appointments_count} upcoming
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      <SemanticBadge tone={p.is_active ? "success" : "neutral"}>
                        {p.is_active ? "Active" : "Inactive"}
                      </SemanticBadge>
                    </td>
                    <td className="px-4 py-3 text-right">
                      <div className="inline-flex items-center gap-1.5">
                        <button
                          type="button"
                          onClick={() => setDetailPatientId(p.patient_id)}
                          className="rounded-md border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                        >
                          Profile
                        </button>
                        <button
                          type="button"
                          onClick={() => openEditModal(p)}
                          className="rounded-md border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                        >
                          Edit MRN
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <PaginationBar
            page={patientsQuery.data?.page ?? 1}
            totalPages={patientsQuery.data?.total_pages ?? 1}
            total={total}
            pageSize={PAGE_SIZE}
            onPageChange={setPage}
          />
        </div>
      )}

      {/* Patient Detail Drawer (PHI-Protected) */}
      <DetailDrawer
        open={detailPatientId !== null}
        title={detailQuery.data?.full_name ?? "Patient Operational Profile"}
        subtitle={
          detailQuery.data
            ? `MRN: ${detailQuery.data.medical_record_number ?? "Unassigned"} · Enrolled ${formatDateTime(detailQuery.data.enrolled_at)}`
            : undefined
        }
        badge={
          detailQuery.data ? (
            <SemanticBadge tone={detailQuery.data.is_active ? "success" : "neutral"}>
              {detailQuery.data.is_active ? "Active Enrollment" : "Inactive"}
            </SemanticBadge>
          ) : null
        }
        onClose={() => setDetailPatientId(null)}
      >
        {detailQuery.isLoading ? (
          <CardGridSkeleton count={2} />
        ) : detailQuery.isError ? (
          <ErrorState
            title="Unable to Load Patient Profile"
            description={errMsg(detailQuery.error, "Could not fetch patient operational record.")}
            onRetry={() => void detailQuery.refetch()}
          />
        ) : detailQuery.data ? (
          <div className="space-y-5">
            <div className="rounded-lg border border-teal-200/80 bg-teal-50/50 p-3 text-xs text-teal-900">
              <p className="font-semibold">Clinical PHI Protected</p>
              <p className="mt-0.5 text-teal-800/90">
                National ID, phone numbers, consultation notes, prescriptions, and clinical
                documents are redacted for HospitalAdmin operational views.
              </p>
            </div>

            <div className="rounded-lg border border-slate-200 bg-white p-4">
              <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                Operational Demographics
              </h4>
              <dl className="mt-3 grid grid-cols-1 gap-3 text-xs sm:grid-cols-2">
                <div>
                  <dt className="text-slate-500">Full Name</dt>
                  <dd className="mt-0.5 font-semibold text-slate-900">{detailQuery.data.full_name}</dd>
                </div>
                <div>
                  <dt className="text-slate-500">Email</dt>
                  <dd className="mt-0.5 font-medium text-slate-800">{detailQuery.data.email ?? "—"}</dd>
                </div>
                <div>
                  <dt className="text-slate-500">Date of Birth</dt>
                  <dd className="mt-0.5 font-medium text-slate-800">
                    {detailQuery.data.date_of_birth ? formatShortDate(detailQuery.data.date_of_birth) : "—"}
                  </dd>
                </div>
                <div>
                  <dt className="text-slate-500">Medical Record No</dt>
                  <dd className="mt-0.5 font-mono font-semibold text-slate-900">
                    {detailQuery.data.medical_record_number ?? "Unassigned"}
                  </dd>
                </div>
              </dl>
            </div>

            <div className="rounded-lg border border-slate-200 bg-white p-4">
              <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                Consent Preferences
              </h4>
              {detailQuery.data.consents.length === 0 ? (
                <p className="mt-2 text-xs text-slate-500">No consent preferences recorded.</p>
              ) : (
                <div className="mt-2.5 space-y-2">
                  {detailQuery.data.consents.map((c) => (
                    <div
                      key={c.consent_type}
                      className="flex items-center justify-between rounded border border-slate-100 bg-slate-50/70 px-3 py-2 text-xs"
                    >
                      <div>
                        <p className="font-semibold text-slate-800">{c.consent_type}</p>
                        <p className="text-[10px] text-slate-500">
                          Policy {c.policy_version} · {formatDateTime(c.updated_at)}
                        </p>
                      </div>
                      <SemanticBadge tone={c.is_granted ? "success" : "neutral"}>
                        {c.is_granted ? "Granted" : "Declined"}
                      </SemanticBadge>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="rounded-lg border border-slate-200 bg-white p-4">
              <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                Recent Hospital Appointments
              </h4>
              {detailQuery.data.recent_appointments.length === 0 ? (
                <p className="mt-2 text-xs text-slate-500">No hospital appointments on record.</p>
              ) : (
                <div className="mt-2.5 divide-y divide-slate-100">
                  {detailQuery.data.recent_appointments.map((a) => (
                    <div
                      key={a.appointment_id}
                      className="flex items-center justify-between py-2 text-xs"
                    >
                      <div>
                        <p className="font-semibold text-slate-900">{a.doctor_name}</p>
                        <p className="font-mono text-[11px] text-slate-500">
                          {a.slot_date} · {a.start_time.slice(0, 5)} ({a.appointment_mode})
                        </p>
                      </div>
                      <SemanticBadge>{a.appointment_status}</SemanticBadge>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        ) : null}
      </DetailDrawer>

      {/* Edit MRN / Enrollment Modal */}
      <FormModal
        open={editTarget !== null}
        title={editTarget ? `Update Enrollment: ${editTarget.full_name}` : "Update Enrollment"}
        errorMessage={formError}
        onClose={() => setEditTarget(null)}
      >
        <form onSubmit={handleEditSubmit} className="space-y-4">
          <div>
            <label htmlFor="patient-mrn" className="block text-xs font-medium text-slate-700">
              Hospital Medical Record Number (MRN)
            </label>
            <input
              id="patient-mrn"
              name="medical_record_number"
              type="text"
              maxLength={60}
              placeholder="e.g. MRN-2026-00412"
              value={mrnDraft}
              onChange={(e) => setMrnDraft(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 font-mono text-sm focus:border-teal-600 focus:outline-none"
            />
          </div>
          <label
            htmlFor="patient-active-enrollment"
            className="inline-flex cursor-pointer items-center gap-2 text-xs font-medium text-slate-700"
          >
            <input
              id="patient-active-enrollment"
              name="is_active"
              type="checkbox"
              checked={activeDraft}
              onChange={(e) => setActiveDraft(e.target.checked)}
              className="rounded border-slate-300 text-teal-700"
            />
            Active enrollment at {selectedHospital?.hospital_name ?? "this hospital"}
          </label>
          <div className="flex justify-end gap-2 border-t border-slate-100 pt-4">
            <button
              type="button"
              onClick={() => setEditTarget(null)}
              className="rounded-md border border-slate-300 px-3.5 py-2 text-xs font-semibold text-slate-700"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={updateMutation.isPending}
              className="rounded-md bg-[#0D7377] px-4 py-2 text-xs font-semibold text-white hover:bg-[#0A5C60] disabled:opacity-50"
            >
              {updateMutation.isPending ? "Saving..." : "Save Enrollment"}
            </button>
          </div>
        </form>
      </FormModal>
    </div>
  );
}
