import { ApiRequestError } from "@mediconnect/api-client";
import type {
  DoctorAuthMethodOption,
  DoctorStatus,
  HospitalDoctorSummary,
} from "@mediconnect/shared-types";
import { useTenantContext } from "@mediconnect/ui";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { AdminIcon } from "../../components/AdminIcon";
import { fetchDepartments, fetchSpecializations, masterDataKeys } from "../master-data/masterDataApi";
import {
  CardGridSkeleton,
  ConfirmDialog,
  DetailDrawer,
  EmptyState,
  ErrorState,
  FilterBar,
  FormModal,
  formatDateTime,
  KpiCard,
  PageHeader,
  PaginationBar,
  SemanticBadge,
  TableSkeleton,
} from "../platform/components/PlatformPrimitives";
import { useToast } from "../platform/components/ToastProvider";
import {
  createHospitalDoctor,
  fetchHospitalDoctorDetail,
  fetchHospitalDoctors,
  hospitalKeys,
  replaceHospitalDoctorDepartments,
  replaceHospitalDoctorSpecializations,
  setHospitalDoctorStatus,
  updateHospitalDoctor,
} from "./hospitalApi";

const PAGE_SIZE = 15;
const WEEKDAY_NAMES = ["", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

function errMsg(err: unknown, fallback: string): string {
  if (err instanceof ApiRequestError) return err.message;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

export function HospitalDoctorsPage() {
  const queryClient = useQueryClient();
  const { selectedHospitalId, selectedHospital } = useTenantContext();
  const { pushToast } = useToast();

  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [departmentFilter, setDepartmentFilter] = useState("");
  const [specializationFilter, setSpecializationFilter] = useState("");
  const [page, setPage] = useState(1);

  const [createOpen, setCreateOpen] = useState(false);
  const [editTarget, setEditTarget] = useState<HospitalDoctorSummary | null>(null);
  const [detailDoctorId, setDetailDoctorId] = useState<number | null>(null);
  const [statusConfirm, setStatusConfirm] = useState<{
    doctor: HospitalDoctorSummary;
    nextStatus: DoctorStatus;
  } | null>(null);

  // Create form state
  const [firstName, setFirstName] = useState("");
  const [lastName, setLastName] = useState("");
  const [regNo, setRegNo] = useState("");
  const [email, setEmail] = useState("");
  const [summary, setSummary] = useState("");
  const [onlineEnabled, setOnlineEnabled] = useState(false);
  const [sendInvitation, setSendInvitation] = useState(true);
  const [authMethods, setAuthMethods] = useState<DoctorAuthMethodOption[]>([
    "local_password",
    "google_oauth",
  ]);
  const [initialStatus, setInitialStatus] = useState<DoctorStatus>("Pending");
  const [selectedDeptIds, setSelectedDeptIds] = useState<number[]>([]);
  const [selectedSpecIds, setSelectedSpecIds] = useState<number[]>([]);
  const [formError, setFormError] = useState<string | null>(null);

  // Drawer assignment draft state
  const [editingDepts, setEditingDepts] = useState(false);
  const [draftDeptIds, setDraftDeptIds] = useState<number[]>([]);
  const [editingSpecs, setEditingSpecs] = useState(false);
  const [draftSpecIds, setDraftSpecIds] = useState<number[]>([]);

  const queryParams: Record<string, string> = {
    page: String(page),
    page_size: String(PAGE_SIZE),
  };
  if (search.trim()) queryParams.search = search.trim();
  if (statusFilter) queryParams.doctor_status = statusFilter;
  if (departmentFilter) queryParams.department_id = departmentFilter;
  if (specializationFilter) queryParams.specialization_id = specializationFilter;

  const doctorsQuery = useQuery({
    queryKey: hospitalKeys.doctors(selectedHospitalId, queryParams),
    queryFn: () => fetchHospitalDoctors(queryParams),
    enabled: selectedHospitalId !== null,
  });

  const departmentsQuery = useQuery({
    queryKey: masterDataKeys.departments(selectedHospitalId, {
      search: "",
      status: "all",
      sortBy: "department_name",
      sortDir: "asc",
      page: 1,
      pageSize: 100,
    }),
    queryFn: () =>
      fetchDepartments({
        search: "",
        status: "all",
        sortBy: "department_name",
        sortDir: "asc",
        page: 1,
        pageSize: 100,
      }),
    enabled: selectedHospitalId !== null,
  });

  const specializationsQuery = useQuery({
    queryKey: masterDataKeys.specializations(selectedHospitalId, {
      search: "",
      status: "all",
      sortBy: "specialization_name",
      sortDir: "asc",
      page: 1,
      pageSize: 100,
    }),
    queryFn: () =>
      fetchSpecializations({
        search: "",
        status: "all",
        sortBy: "specialization_name",
        sortDir: "asc",
        page: 1,
        pageSize: 100,
      }),
    enabled: selectedHospitalId !== null,
  });

  const detailQuery = useQuery({
    queryKey: hospitalKeys.doctorDetail(selectedHospitalId, detailDoctorId),
    queryFn: () => fetchHospitalDoctorDetail(detailDoctorId!),
    enabled: selectedHospitalId !== null && detailDoctorId !== null,
  });

  const invalidateAll = async () => {
    await queryClient.invalidateQueries({ queryKey: ["hospital", selectedHospitalId] });
    await queryClient.invalidateQueries({ queryKey: ["admin-dashboard", selectedHospitalId] });
  };

  const createMutation = useMutation({
    mutationFn: createHospitalDoctor,
    onSuccess: async (created) => {
      await invalidateAll();
      setCreateOpen(false);
      pushToast({
        tone: "success",
        title: "Doctor onboarded",
        description: `${created.full_name} has been added to ${selectedHospital?.hospital_name ?? "this hospital"}.`,
      });
    },
    onError: (err) => setFormError(errMsg(err, "Unable to onboard doctor.")),
  });

  const updateMutation = useMutation({
    mutationFn: (vars: {
      doctorId: number;
      payload: {
        first_name: string;
        last_name: string;
        professional_registration_no: string;
        profile_summary: string | null;
        is_online_enabled: boolean;
      };
    }) => updateHospitalDoctor(vars.doctorId, vars.payload),
    onSuccess: async (updated) => {
      await invalidateAll();
      setEditTarget(null);
      pushToast({
        tone: "success",
        title: "Doctor profile updated",
        description: `Saved profile changes for ${updated.full_name}.`,
      });
    },
    onError: (err) => setFormError(errMsg(err, "Unable to update doctor profile.")),
  });

  const statusMutation = useMutation({
    mutationFn: (vars: { doctorId: number; nextStatus: DoctorStatus }) =>
      setHospitalDoctorStatus(vars.doctorId, vars.nextStatus),
    onSuccess: async (updated) => {
      await invalidateAll();
      setStatusConfirm(null);
      pushToast({
        tone: "success",
        title: "Doctor status updated",
        description: `${updated.full_name} is now ${updated.doctor_status}.`,
      });
    },
    onError: (err) =>
      pushToast({
        tone: "error",
        title: "Status update failed",
        description: errMsg(err, "Could not update doctor status."),
      }),
  });

  const deptAssignMutation = useMutation({
    mutationFn: (vars: { doctorId: number; departmentIds: number[] }) =>
      replaceHospitalDoctorDepartments(vars.doctorId, vars.departmentIds),
    onSuccess: async () => {
      await invalidateAll();
      setEditingDepts(false);
      pushToast({ tone: "success", title: "Departments updated" });
    },
    onError: (err) =>
      pushToast({
        tone: "error",
        title: "Update failed",
        description: errMsg(err, "Unable to update doctor departments."),
      }),
  });

  const specAssignMutation = useMutation({
    mutationFn: (vars: { doctorId: number; specializationIds: number[] }) =>
      replaceHospitalDoctorSpecializations(vars.doctorId, vars.specializationIds),
    onSuccess: async () => {
      await invalidateAll();
      setEditingSpecs(false);
      pushToast({ tone: "success", title: "Specializations updated" });
    },
    onError: (err) =>
      pushToast({
        tone: "error",
        title: "Update failed",
        description: errMsg(err, "Unable to update doctor specializations."),
      }),
  });

  const openCreateModal = () => {
    setFormError(null);
    setFirstName("");
    setLastName("");
    setRegNo("");
    setEmail("");
    setSummary("");
    setOnlineEnabled(false);
    setSendInvitation(true);
    setInitialStatus("Pending");
    setSelectedDeptIds([]);
    setSelectedSpecIds([]);
    setCreateOpen(true);
  };

  const openEditModal = (doc: HospitalDoctorSummary) => {
    setFormError(null);
    setFirstName(doc.first_name);
    setLastName(doc.last_name);
    setRegNo(doc.professional_registration_no);
    setSummary(doc.profile_summary ?? "");
    setOnlineEnabled(doc.is_online_enabled);
    setEditTarget(doc);
  };

  const handleCreateSubmit = (e: FormEvent) => {
    e.preventDefault();
    setFormError(null);
    if (!firstName.trim() || !lastName.trim() || !regNo.trim() || !email.trim()) {
      setFormError("First name, last name, registration number, and email address are required.");
      return;
    }
    if (sendInvitation && authMethods.length === 0) {
      setFormError("Select at least one sign-in method when sending a doctor invitation.");
      return;
    }
    createMutation.mutate({
      first_name: firstName.trim(),
      last_name: lastName.trim(),
      professional_registration_no: regNo.trim(),
      email: email.trim().toLowerCase(),
      profile_summary: summary.trim() || null,
      is_online_enabled: onlineEnabled,
      doctor_status: sendInvitation ? "Pending" : initialStatus,
      department_ids: selectedDeptIds,
      specialization_ids: selectedSpecIds,
      send_invitation: sendInvitation,
      auth_method: authMethods.includes("local_password") ? "local_password" : "entra_b2b",
      auth_methods: sendInvitation ? authMethods : undefined,
    });
  };

  const handleEditSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!editTarget) return;
    setFormError(null);
    if (!firstName.trim() || !lastName.trim() || !regNo.trim()) {
      setFormError("First name, last name, and registration number are required.");
      return;
    }
    updateMutation.mutate({
      doctorId: editTarget.doctor_id,
      payload: {
        first_name: firstName.trim(),
        last_name: lastName.trim(),
        professional_registration_no: regNo.trim(),
        profile_summary: summary.trim() || null,
        is_online_enabled: onlineEnabled,
      },
    });
  };

  const toggleId = (list: number[], id: number) =>
    list.includes(id) ? list.filter((x) => x !== id) : [...list, id];

  const items = doctorsQuery.data?.items ?? [];
  const total = doctorsQuery.data?.total ?? 0;
  const activeCount = items.filter((d) => d.doctor_status === "Active").length;
  const pendingCount = items.filter((d) => d.doctor_status === "Pending").length;
  const onlineCount = items.filter((d) => d.is_online_enabled).length;
  const departments = departmentsQuery.data?.items ?? [];
  const specializations = specializationsQuery.data?.items ?? [];
  const hasFilters = Boolean(search || statusFilter || departmentFilter || specializationFilter);

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Clinical Roster"
        title="Hospital Doctors"
        description={`Manage physician profiles, clinical department coverage, specializations, and active scheduling status for ${selectedHospital?.hospital_name ?? "this hospital"}.`}
        actions={
          <button
            type="button"
            onClick={openCreateModal}
            className="inline-flex items-center gap-1.5 rounded-lg bg-[#0D7377] px-3.5 py-2 text-xs font-semibold text-white shadow-sm transition-colors hover:bg-[#0A5C60] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-500"
          >
            <AdminIcon name="plus" className="h-4 w-4" />
            Add Doctor
          </button>
        }
      />

      {doctorsQuery.isLoading ? (
        <CardGridSkeleton count={4} />
      ) : (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <KpiCard
            label="Matched Doctors"
            value={total}
            subtext="Scoped to this hospital"
            icon="stethoscope"
            tone="teal"
          />
          <KpiCard
            label="Active on Page"
            value={activeCount}
            subtext="Eligible for slot booking"
            icon="userCheck"
            tone="success"
          />
          <KpiCard
            label="Pending Onboarding"
            value={pendingCount}
            subtext="Awaiting activation"
            icon="hourglass"
            tone={pendingCount > 0 ? "warning" : "neutral"}
          />
          <KpiCard
            label="Online Consultations"
            value={onlineCount}
            subtext="Telehealth enabled on page"
            icon="activity"
            tone="teal"
          />
        </div>
      )}

      <FilterBar
        searchValue={search}
        onSearchChange={(val) => {
          setSearch(val);
          setPage(1);
        }}
        searchPlaceholder="Search by doctor name, registration no, or email..."
        searchLabel="Search hospital doctors"
        hasActiveFilters={hasFilters}
        onReset={() => {
          setSearch("");
          setStatusFilter("");
          setDepartmentFilter("");
          setSpecializationFilter("");
          setPage(1);
        }}
      >
        <select
          id="doctor-status-filter"
          name="doctor_status_filter"
          aria-label="Filter by doctor status"
          value={statusFilter}
          onChange={(e) => {
            setStatusFilter(e.target.value);
            setPage(1);
          }}
          className="rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-700 focus:border-teal-600 focus:outline-none focus:ring-2 focus:ring-teal-500/20"
        >
          <option value="">All statuses</option>
          <option value="Active">Active</option>
          <option value="Pending">Pending</option>
          <option value="Inactive">Inactive</option>
        </select>

        <select
          id="doctor-department-filter"
          name="doctor_department_filter"
          aria-label="Filter by department"
          value={departmentFilter}
          onChange={(e) => {
            setDepartmentFilter(e.target.value);
            setPage(1);
          }}
          className="rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-700 focus:border-teal-600 focus:outline-none focus:ring-2 focus:ring-teal-500/20"
        >
          <option value="">All departments</option>
          {departments.map((d) => (
            <option key={d.department_id} value={String(d.department_id)}>
              {d.department_name}
            </option>
          ))}
        </select>

        <select
          id="doctor-specialization-filter"
          name="doctor_specialization_filter"
          aria-label="Filter by specialization"
          value={specializationFilter}
          onChange={(e) => {
            setSpecializationFilter(e.target.value);
            setPage(1);
          }}
          className="rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-700 focus:border-teal-600 focus:outline-none focus:ring-2 focus:ring-teal-500/20"
        >
          <option value="">All specializations</option>
          {specializations.map((s) => (
            <option key={s.specialization_id} value={String(s.specialization_id)}>
              {s.specialization_name}
            </option>
          ))}
        </select>
      </FilterBar>

      {doctorsQuery.isLoading ? (
        <TableSkeleton rows={6} cols={6} />
      ) : doctorsQuery.isError ? (
        <ErrorState
          title="Unable to Load Hospital Doctors"
          description={errMsg(doctorsQuery.error, "Failed to load hospital doctor roster.")}
          onRetry={() => void doctorsQuery.refetch()}
        />
      ) : items.length === 0 ? (
        <EmptyState
          icon="stethoscope"
          title={hasFilters ? "No doctors match your filters" : "No doctors registered yet"}
          description={
            hasFilters
              ? "Try broadening your search or clearing one of the active filters."
              : "Onboard physicians to assign clinical departments, configure schedules, and accept appointments."
          }
          action={
            !hasFilters && (
              <button
                type="button"
                onClick={openCreateModal}
                className="rounded-lg bg-[#0D7377] px-4 py-2 text-xs font-semibold text-white hover:bg-[#0A5C60]"
              >
                Add First Doctor
              </button>
            )
          }
        />
      ) : (
        <div className="overflow-hidden rounded-lg border border-slate-200/90 bg-white shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
              <thead className="bg-slate-50/80 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                <tr>
                  <th className="px-4 py-3">Doctor &amp; Credentials</th>
                  <th className="px-4 py-3">Departments</th>
                  <th className="px-4 py-3">Specializations</th>
                  <th className="px-4 py-3">Availability</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {items.map((doc) => (
                  <tr
                    key={doc.doctor_id}
                    className="transition-colors hover:bg-teal-50/30"
                  >
                    <td className="px-4 py-3">
                      <button
                        type="button"
                        onClick={() => {
                          setEditingDepts(false);
                          setEditingSpecs(false);
                          setDetailDoctorId(doc.doctor_id);
                        }}
                        className="text-left font-semibold text-slate-900 hover:text-teal-700 hover:underline"
                      >
                        {doc.full_name}
                      </button>
                      <p className="mt-0.5 font-mono text-[11px] text-slate-500">
                        Reg: {doc.professional_registration_no}
                      </p>
                      {doc.email && (
                        <p className="truncate text-xs text-slate-500">{doc.email}</p>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      {doc.departments.length > 0 ? (
                        <div className="flex flex-wrap gap-1">
                          {doc.departments.map((d) => (
                            <span
                              key={d.department_id}
                              className="rounded border border-slate-200 bg-slate-50 px-2 py-0.5 text-[11px] font-medium text-slate-700"
                            >
                              {d.department_name}
                            </span>
                          ))}
                        </div>
                      ) : (
                        <span className="text-xs text-slate-400">Unassigned</span>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      {doc.specializations.length > 0 ? (
                        <div className="flex flex-wrap gap-1">
                          {doc.specializations.map((s) => (
                            <span
                              key={s.specialization_id}
                              className="rounded border border-teal-200/70 bg-teal-50/60 px-2 py-0.5 text-[11px] font-medium text-teal-800"
                            >
                              {s.specialization_name}
                            </span>
                          ))}
                        </div>
                      ) : (
                        <span className="text-xs text-slate-400">None assigned</span>
                      )}
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-600">
                      <p className="font-medium text-slate-800">
                        {doc.working_hours_count} schedule block{doc.working_hours_count === 1 ? "" : "s"}
                      </p>
                      <p className="text-[11px] text-slate-500">
                        {doc.upcoming_appointments_count} upcoming ·{" "}
                        {doc.is_online_enabled ? "Telehealth + In-person" : "In-person only"}
                      </p>
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex flex-col items-start gap-1">
                        <SemanticBadge>{doc.doctor_status}</SemanticBadge>
                        {!doc.identity_linked && (
                          <span className="text-[10px] font-medium text-amber-700">
                            Pending Entra link
                          </span>
                        )}
                      </div>
                    </td>
                    <td className="px-4 py-3 text-right">
                      <div className="inline-flex flex-wrap items-center justify-end gap-1.5">
                        <button
                          type="button"
                          onClick={() => {
                            setEditingDepts(false);
                            setEditingSpecs(false);
                            setDetailDoctorId(doc.doctor_id);
                          }}
                          className="rounded-md border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                        >
                          Inspect
                        </button>
                        <button
                          type="button"
                          onClick={() => openEditModal(doc)}
                          className="rounded-md border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                        >
                          Edit
                        </button>
                        {doc.doctor_status !== "Active" ? (
                          <button
                            type="button"
                            onClick={() =>
                              setStatusConfirm({ doctor: doc, nextStatus: "Active" })
                            }
                            className="rounded-md border border-emerald-200 bg-emerald-50 px-2.5 py-1 text-xs font-medium text-emerald-800 hover:bg-emerald-100"
                          >
                            Activate
                          </button>
                        ) : (
                          <button
                            type="button"
                            onClick={() =>
                              setStatusConfirm({ doctor: doc, nextStatus: "Inactive" })
                            }
                            className="rounded-md border border-amber-200 bg-amber-50 px-2.5 py-1 text-xs font-medium text-amber-800 hover:bg-amber-100"
                          >
                            Deactivate
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <PaginationBar
            page={doctorsQuery.data?.page ?? 1}
            totalPages={doctorsQuery.data?.total_pages ?? 1}
            total={total}
            pageSize={PAGE_SIZE}
            onPageChange={setPage}
          />
        </div>
      )}

      {/* Create Doctor Modal */}
      <FormModal
        open={createOpen}
        title="Add Hospital Doctor"
        description={`Create or affiliate a clinician record scoped to ${selectedHospital?.hospital_name ?? "this hospital"}.`}
        errorMessage={formError}
        onClose={() => setCreateOpen(false)}
        size="lg"
      >
        <form onSubmit={handleCreateSubmit} className="space-y-4">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label htmlFor="doc-first-name" className="block text-xs font-medium text-slate-700">
                First Name *
              </label>
              <input
                id="doc-first-name"
                name="first_name"
                autoComplete="given-name"
                type="text"
                required
                value={firstName}
                onChange={(e) => setFirstName(e.target.value)}
                className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-teal-600 focus:outline-none focus:ring-2 focus:ring-teal-500/20"
              />
            </div>
            <div>
              <label htmlFor="doc-last-name" className="block text-xs font-medium text-slate-700">
                Last Name *
              </label>
              <input
                id="doc-last-name"
                name="last_name"
                autoComplete="family-name"
                type="text"
                required
                value={lastName}
                onChange={(e) => setLastName(e.target.value)}
                className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-teal-600 focus:outline-none focus:ring-2 focus:ring-teal-500/20"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label htmlFor="doc-reg-no" className="block text-xs font-medium text-slate-700">
                Professional Registration No *
              </label>
              <input
                id="doc-reg-no"
                name="registration_number"
                type="text"
                required
                placeholder="e.g. GMC-782341"
                value={regNo}
                onChange={(e) => setRegNo(e.target.value)}
                className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-teal-600 focus:outline-none focus:ring-2 focus:ring-teal-500/20"
              />
            </div>
            <div>
              <label htmlFor="doc-email" className="block text-xs font-medium text-slate-700">
                Email Address *
              </label>
              <input
                id="doc-email"
                name="email"
                autoComplete="email"
                type="email"
                required
                placeholder="doctor@hospital.org"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-teal-600 focus:outline-none focus:ring-2 focus:ring-teal-500/20"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label htmlFor="doc-status" className="block text-xs font-medium text-slate-700">
                Initial Hospital Status
              </label>
              <select
                id="doc-status"
                name="doctor_status"
                value={initialStatus}
                onChange={(e) => setInitialStatus(e.target.value as DoctorStatus)}
                className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm focus:border-teal-600 focus:outline-none"
              >
                <option value="Active">Active (bookable)</option>
                <option value="Pending">Pending verification</option>
                <option value="Inactive">Inactive</option>
              </select>
            </div>
            <div className="flex items-end pb-2">
              <label htmlFor="doc-online-enabled" className="inline-flex cursor-pointer items-center gap-2 text-xs font-medium text-slate-700">
                <input
                  id="doc-online-enabled"
                  name="is_online_enabled"
                  type="checkbox"
                  checked={onlineEnabled}
                  onChange={(e) => setOnlineEnabled(e.target.checked)}
                  className="h-4 w-4 rounded border-slate-300 text-teal-700 focus:ring-teal-500"
                />
                Enable online telehealth consultations
              </label>
            </div>
          </div>

          <div>
            <label htmlFor="doc-summary" className="block text-xs font-medium text-slate-700">
              Clinical Bio / Profile Summary
            </label>
            <textarea
              id="doc-summary"
              name="profile_summary"
              rows={2}
              value={summary}
              onChange={(e) => setSummary(e.target.value)}
              placeholder="Board certifications, clinical focus, languages..."
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-teal-600 focus:outline-none focus:ring-2 focus:ring-teal-500/20"
            />
          </div>

          {departments.length > 0 && (
            <div>
              <p className="text-xs font-medium text-slate-700">Assign Departments</p>
              <div className="mt-1.5 flex max-h-28 flex-wrap gap-2 overflow-y-auto rounded-md border border-slate-200 bg-slate-50/70 p-2.5">
                {departments.map((d) => {
                  const checkboxId = `create-doc-dept-${d.department_id}`;
                  return (
                    <label
                      key={d.department_id}
                      htmlFor={checkboxId}
                      className="inline-flex cursor-pointer items-center gap-1.5 rounded border border-slate-200 bg-white px-2.5 py-1 text-xs text-slate-700"
                    >
                      <input
                        id={checkboxId}
                        name={`create_doc_department_${d.department_id}`}
                        type="checkbox"
                        checked={selectedDeptIds.includes(d.department_id)}
                        onChange={() => {
                          const nextDepts = toggleId(selectedDeptIds, d.department_id);
                          setSelectedDeptIds(nextDepts);
                          const hasMappings = departments.some(
                            (dept) => (dept.associated_specializations?.length ?? 0) > 0,
                          );
                          if (hasMappings) {
                            const allowedSpecIds = new Set(
                              departments
                                .filter((dept) => nextDepts.includes(dept.department_id))
                                .flatMap((dept) =>
                                  (dept.associated_specializations ?? []).map(
                                    (sp) => sp.specialization_id,
                                  ),
                                ),
                            );
                            setSelectedSpecIds((prev) =>
                              prev.filter((sid) => allowedSpecIds.has(sid)),
                            );
                          }
                        }}
                        className="rounded border-slate-300 text-teal-700"
                      />
                      {d.department_name}
                    </label>
                  );
                })}
              </div>
            </div>
          )}

          {specializations.length > 0 && (() => {
            const hasMappings = departments.some(
              (dept) => (dept.associated_specializations?.length ?? 0) > 0,
            );
            const allowedSpecIds = new Set(
              departments
                .filter((dept) => selectedDeptIds.includes(dept.department_id))
                .flatMap((dept) =>
                  (dept.associated_specializations ?? []).map((sp) => sp.specialization_id),
                ),
            );
            const activeSpecs = specializations.filter((s) => s.is_active);
            const visibleSpecs = hasMappings
              ? activeSpecs.filter((s) => allowedSpecIds.has(s.specialization_id))
              : activeSpecs;
            return (
              <div>
                <p className="text-xs font-medium text-slate-700">Assign Specializations</p>
                <div className="mt-1.5 flex max-h-28 flex-wrap gap-2 overflow-y-auto rounded-md border border-slate-200 bg-slate-50/70 p-2.5">
                  {hasMappings && selectedDeptIds.length === 0 ? (
                    <span className="text-xs text-slate-500">
                      Select one or more departments above to view compatible specializations.
                    </span>
                  ) : visibleSpecs.length === 0 ? (
                    <span className="text-xs text-slate-500">
                      No specializations are linked to the selected departments.
                    </span>
                  ) : (
                    visibleSpecs.map((s) => {
                      const checkboxId = `create-doc-spec-${s.specialization_id}`;
                      return (
                        <label
                          key={s.specialization_id}
                          htmlFor={checkboxId}
                          className="inline-flex cursor-pointer items-center gap-1.5 rounded border border-slate-200 bg-white px-2.5 py-1 text-xs text-slate-700"
                        >
                          <input
                            id={checkboxId}
                            name={`create_doc_specialization_${s.specialization_id}`}
                            type="checkbox"
                            checked={selectedSpecIds.includes(s.specialization_id)}
                            onChange={() =>
                              setSelectedSpecIds((prev) => toggleId(prev, s.specialization_id))
                            }
                            className="rounded border-slate-300 text-teal-700"
                          />
                          {s.specialization_name}
                        </label>
                      );
                    })
                  )}
                </div>
              </div>
            );
          })()}

          <div className="space-y-3 rounded-lg border border-teal-200 bg-teal-50/40 p-3.5">
            <div>
              <h3 className="text-xs font-semibold uppercase tracking-wider text-teal-900">
                Doctor Account &amp; Invitation
              </h3>
              <p className="mt-0.5 text-[11px] text-slate-600">
                How can this doctor sign in to {selectedHospital?.hospital_name ?? "this hospital"}?
              </p>
            </div>

            <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
              {(
                [
                  {
                    id: "local_password" as const,
                    label: "Email & Password",
                    hint: "Secure activation link & password setup.",
                  },
                  {
                    id: "google_oauth" as const,
                    label: "Google",
                    hint: "Activate with verified Google account.",
                  },
                  {
                    id: "entra_b2b" as const,
                    label: "Microsoft Entra ID",
                    hint: "Enterprise identity & Entra MFA.",
                  },
                ] as const
              ).map((opt) => {
                const checked = authMethods.includes(opt.id);
                return (
                  <label
                    key={opt.id}
                    className={`flex cursor-pointer items-start gap-2 rounded-md border p-2.5 text-xs transition ${
                      checked
                        ? "border-teal-500 bg-white shadow-2xs"
                        : "border-slate-200 bg-white/60 hover:bg-white"
                    }`}
                  >
                    <input
                      type="checkbox"
                      checked={checked}
                      onChange={() =>
                        setAuthMethods((prev) =>
                          prev.includes(opt.id)
                            ? prev.filter((m) => m !== opt.id)
                            : [...prev, opt.id],
                        )
                      }
                      className="mt-0.5 rounded border-slate-300 text-teal-700"
                    />
                    <span>
                      <span className="block font-semibold text-slate-900">{opt.label}</span>
                      <span className="block text-[10.5px] leading-snug text-slate-500">
                        {opt.hint}
                      </span>
                    </span>
                  </label>
                );
              })}
            </div>

            <label
              htmlFor="doc-send-invitation"
              className="flex items-start gap-2.5 border-t border-teal-200/70 pt-2.5 text-xs text-slate-800"
            >
              <input
                id="doc-send-invitation"
                name="send_invitation"
                type="checkbox"
                checked={sendInvitation}
                onChange={(e) => {
                  const checked = e.target.checked;
                  setSendInvitation(checked);
                  if (checked) {
                    setInitialStatus("Pending");
                  }
                }}
                className="mt-0.5 rounded border-slate-300 text-teal-700"
              />
              <span>
                <span className="font-semibold text-slate-900">
                  Send invitation after saving
                </span>
                <span className="block text-[11px] text-slate-600">
                  The doctor remains Pending until identity verification and required security
                  checks are completed.
                </span>
              </span>
            </label>
          </div>

          <div className="flex justify-end gap-2 border-t border-slate-100 pt-4">
            <button
              type="button"
              onClick={() => setCreateOpen(false)}
              className="rounded-md border border-slate-300 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={createMutation.isPending}
              className="rounded-md bg-[#0D7377] px-4 py-2 text-xs font-semibold text-white hover:bg-[#0A5C60] disabled:opacity-50"
            >
              {createMutation.isPending ? "Saving..." : "Save Doctor"}
            </button>
          </div>
        </form>
      </FormModal>

      {/* Edit Doctor Modal */}
      <FormModal
        open={editTarget !== null}
        title={editTarget ? `Edit ${editTarget.full_name}` : "Edit Doctor"}
        errorMessage={formError}
        onClose={() => setEditTarget(null)}
      >
        <form onSubmit={handleEditSubmit} className="space-y-4">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label htmlFor="edit-doc-first" className="block text-xs font-medium text-slate-700">
                First Name *
              </label>
              <input
                id="edit-doc-first"
                name="edit_first_name"
                autoComplete="given-name"
                type="text"
                required
                value={firstName}
                onChange={(e) => setFirstName(e.target.value)}
                className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label htmlFor="edit-doc-last" className="block text-xs font-medium text-slate-700">
                Last Name *
              </label>
              <input
                id="edit-doc-last"
                name="edit_last_name"
                autoComplete="family-name"
                type="text"
                required
                value={lastName}
                onChange={(e) => setLastName(e.target.value)}
                className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
          </div>
          <div>
            <label htmlFor="edit-doc-reg" className="block text-xs font-medium text-slate-700">
              Professional Registration No *
            </label>
            <input
              id="edit-doc-reg"
              name="edit_registration_number"
              type="text"
              required
              value={regNo}
              onChange={(e) => setRegNo(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label htmlFor="edit-doc-summary" className="block text-xs font-medium text-slate-700">
              Profile Summary
            </label>
            <textarea
              id="edit-doc-summary"
              name="edit_profile_summary"
              rows={3}
              value={summary}
              onChange={(e) => setSummary(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <label htmlFor="edit-doc-online-enabled" className="inline-flex cursor-pointer items-center gap-2 text-xs font-medium text-slate-700">
            <input
              id="edit-doc-online-enabled"
              name="edit_is_online_enabled"
              type="checkbox"
              checked={onlineEnabled}
              onChange={(e) => setOnlineEnabled(e.target.checked)}
              className="h-4 w-4 rounded border-slate-300 text-teal-700"
            />
            Online telehealth consultations enabled
          </label>
          <div className="space-y-3 rounded-lg border border-teal-200 bg-teal-50/40 p-3.5">
            <div>
              <h3 className="text-xs font-semibold uppercase tracking-wider text-teal-900">
                Doctor Account &amp; Invitation
              </h3>
              <p className="mt-0.5 text-[11px] text-slate-600">
                How can this doctor sign in to {selectedHospital?.hospital_name ?? "this hospital"}?
              </p>
            </div>

            <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
              {(
                [
                  {
                    id: "local_password" as const,
                    label: "Email & Password",
                    hint: "Secure activation link & password setup.",
                  },
                  {
                    id: "google_oauth" as const,
                    label: "Google",
                    hint: "Activate with verified Google account.",
                  },
                  {
                    id: "entra_b2b" as const,
                    label: "Microsoft Entra ID",
                    hint: "Enterprise identity & Entra MFA.",
                  },
                ] as const
              ).map((opt) => {
                const checked = authMethods.includes(opt.id);
                return (
                  <label
                    key={opt.id}
                    className={`flex cursor-pointer items-start gap-2 rounded-md border p-2.5 text-xs transition ${
                      checked
                        ? "border-teal-500 bg-white shadow-2xs"
                        : "border-slate-200 bg-white/60 hover:bg-white"
                    }`}
                  >
                    <input
                      type="checkbox"
                      checked={checked}
                      onChange={() =>
                        setAuthMethods((prev) =>
                          prev.includes(opt.id)
                            ? prev.filter((m) => m !== opt.id)
                            : [...prev, opt.id],
                        )
                      }
                      className="mt-0.5 rounded border-slate-300 text-teal-700"
                    />
                    <span>
                      <span className="block font-semibold text-slate-900">{opt.label}</span>
                      <span className="block text-[10.5px] leading-snug text-slate-500">
                        {opt.hint}
                      </span>
                    </span>
                  </label>
                );
              })}
            </div>

            <label
              htmlFor="doc-send-invitation"
              className="flex items-start gap-2.5 border-t border-teal-200/70 pt-2.5 text-xs text-slate-800"
            >
              <input
                id="doc-send-invitation"
                name="send_invitation"
                type="checkbox"
                checked={sendInvitation}
                onChange={(e) => {
                  const checked = e.target.checked;
                  setSendInvitation(checked);
                  if (checked) {
                    setInitialStatus("Pending");
                  }
                }}
                className="mt-0.5 rounded border-slate-300 text-teal-700"
              />
              <span>
                <span className="font-semibold text-slate-900">
                  Send invitation after saving
                </span>
                <span className="block text-[11px] text-slate-600">
                  The doctor remains Pending until identity verification and required security
                  checks are completed.
                </span>
              </span>
            </label>
          </div>

          <div className="flex justify-end gap-2 border-t border-slate-100 pt-4">
            <button
              type="button"
              onClick={() => setEditTarget(null)}
              className="rounded-md border border-slate-300 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={updateMutation.isPending}
              className="rounded-md bg-[#0D7377] px-4 py-2 text-xs font-semibold text-white hover:bg-[#0A5C60] disabled:opacity-50"
            >
              {updateMutation.isPending ? "Updating..." : "Save Changes"}
            </button>
          </div>
        </form>
      </FormModal>

      {/* Doctor Detail Slide-Over Drawer */}
      <DetailDrawer
        open={detailDoctorId !== null}
        title={detailQuery.data?.full_name ?? "Doctor Profile"}
        subtitle={
          detailQuery.data
            ? `Reg: ${detailQuery.data.professional_registration_no} · Joined ${formatDateTime(detailQuery.data.joined_at)}`
            : undefined
        }
        badge={
          detailQuery.data ? <SemanticBadge>{detailQuery.data.doctor_status}</SemanticBadge> : null
        }
        onClose={() => setDetailDoctorId(null)}
      >
        {detailQuery.isLoading ? (
          <CardGridSkeleton count={2} />
        ) : detailQuery.isError ? (
          <ErrorState
            title="Unable to Load Doctor Details"
            description={errMsg(detailQuery.error, "Could not load doctor profile.")}
            onRetry={() => void detailQuery.refetch()}
          />
        ) : detailQuery.data ? (
          <div className="space-y-5">
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              <div className="rounded-lg border border-slate-200 bg-slate-50/70 p-3">
                <p className="text-[10px] font-semibold uppercase text-slate-500">Total Slots</p>
                <p className="mt-1 text-lg font-semibold tabular-nums text-slate-900">
                  {detailQuery.data.total_slots}
                </p>
              </div>
              <div className="rounded-lg border border-slate-200 bg-slate-50/70 p-3">
                <p className="text-[10px] font-semibold uppercase text-slate-500">Available</p>
                <p className="mt-1 text-lg font-semibold tabular-nums text-teal-700">
                  {detailQuery.data.available_slots}
                </p>
              </div>
              <div className="rounded-lg border border-slate-200 bg-slate-50/70 p-3">
                <p className="text-[10px] font-semibold uppercase text-slate-500">Booked</p>
                <p className="mt-1 text-lg font-semibold tabular-nums text-slate-900">
                  {detailQuery.data.booked_appointments}
                </p>
              </div>
              <div className="rounded-lg border border-slate-200 bg-slate-50/70 p-3">
                <p className="text-[10px] font-semibold uppercase text-slate-500">Completed</p>
                <p className="mt-1 text-lg font-semibold tabular-nums text-emerald-700">
                  {detailQuery.data.completed_appointments}
                </p>
              </div>
            </div>

            {detailQuery.data.profile_summary && (
              <div className="rounded-lg border border-slate-200 bg-white p-3.5">
                <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                  Clinical Summary
                </p>
                <p className="mt-1 text-xs leading-relaxed text-slate-700">
                  {detailQuery.data.profile_summary}
                </p>
              </div>
            )}

            {/* Department Assignments */}
            <div className="rounded-lg border border-slate-200 bg-white p-4">
              <div className="flex items-center justify-between">
                <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-700">
                  Department Assignments
                </h4>
                {!editingDepts ? (
                  <button
                    type="button"
                    onClick={() => {
                      setDraftDeptIds(detailQuery.data!.departments.map((d) => d.department_id));
                      setEditingDepts(true);
                    }}
                    className="text-xs font-semibold text-teal-700 hover:underline"
                  >
                    Manage
                  </button>
                ) : (
                  <div className="flex gap-2">
                    <button
                      type="button"
                      onClick={() => setEditingDepts(false)}
                      className="text-xs text-slate-500 hover:text-slate-700"
                    >
                      Cancel
                    </button>
                    <button
                      type="button"
                      disabled={deptAssignMutation.isPending}
                      onClick={() =>
                        deptAssignMutation.mutate({
                          doctorId: detailQuery.data!.doctor_id,
                          departmentIds: draftDeptIds,
                        })
                      }
                      className="rounded bg-[#0D7377] px-2.5 py-0.5 text-xs font-semibold text-white"
                    >
                      Save
                    </button>
                  </div>
                )}
              </div>
              {editingDepts ? (
                <div className="mt-3 flex flex-wrap gap-2">
                  {departments.map((d) => {
                    const checkboxId = `drawer-doc-dept-${d.department_id}`;
                    return (
                      <label
                        key={d.department_id}
                        htmlFor={checkboxId}
                        className="inline-flex cursor-pointer items-center gap-1.5 rounded border border-slate-200 px-2.5 py-1 text-xs"
                      >
                        <input
                          id={checkboxId}
                          name={`drawer_doc_department_${d.department_id}`}
                          type="checkbox"
                          checked={draftDeptIds.includes(d.department_id)}
                          onChange={() =>
                            setDraftDeptIds((prev) => toggleId(prev, d.department_id))
                          }
                        />
                        {d.department_name}
                      </label>
                    );
                  })}
                </div>
              ) : detailQuery.data.departments.length > 0 ? (
                <div className="mt-2.5 flex flex-wrap gap-1.5">
                  {detailQuery.data.departments.map((d) => (
                    <SemanticBadge key={d.department_id} tone="info" showDot={false}>
                      {d.department_name}
                    </SemanticBadge>
                  ))}
                </div>
              ) : (
                <p className="mt-2 text-xs text-slate-500">No departments assigned.</p>
              )}
            </div>

            {/* Specialization Assignments */}
            <div className="rounded-lg border border-slate-200 bg-white p-4">
              <div className="flex items-center justify-between">
                <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-700">
                  Specializations
                </h4>
                {!editingSpecs ? (
                  <button
                    type="button"
                    onClick={() => {
                      setDraftSpecIds(
                        detailQuery.data!.specializations.map((s) => s.specialization_id),
                      );
                      setEditingSpecs(true);
                    }}
                    className="text-xs font-semibold text-teal-700 hover:underline"
                  >
                    Manage
                  </button>
                ) : (
                  <div className="flex gap-2">
                    <button
                      type="button"
                      onClick={() => setEditingSpecs(false)}
                      className="text-xs text-slate-500 hover:text-slate-700"
                    >
                      Cancel
                    </button>
                    <button
                      type="button"
                      disabled={specAssignMutation.isPending}
                      onClick={() =>
                        specAssignMutation.mutate({
                          doctorId: detailQuery.data!.doctor_id,
                          specializationIds: draftSpecIds,
                        })
                      }
                      className="rounded bg-[#0D7377] px-2.5 py-0.5 text-xs font-semibold text-white"
                    >
                      Save
                    </button>
                  </div>
                )}
              </div>
              {editingSpecs ? (
                <div className="mt-3 flex flex-wrap gap-2">
                  {(() => {
                    const docDeptIds = detailQuery.data!.departments.map((d) => d.department_id);
                    const hasMappings = departments.some(
                      (dept) => (dept.associated_specializations?.length ?? 0) > 0,
                    );
                    const allowedSpecIds = new Set(
                      departments
                        .filter((dept) => docDeptIds.includes(dept.department_id))
                        .flatMap((dept) =>
                          (dept.associated_specializations ?? []).map((sp) => sp.specialization_id),
                        ),
                    );
                    const filteredSpecs = specializations.filter((s) => {
                      const isAlreadyAssigned = draftSpecIds.includes(s.specialization_id);
                      if (!s.is_active && !isAlreadyAssigned) return false;
                      if (hasMappings && !isAlreadyAssigned) {
                        return allowedSpecIds.has(s.specialization_id);
                      }
                      return true;
                    });
                    if (filteredSpecs.length === 0) {
                      return (
                        <span className="text-xs text-slate-500">
                          No specializations are linked to this doctor&apos;s assigned departments.
                        </span>
                      );
                    }
                    return filteredSpecs.map((s) => {
                      const checkboxId = `drawer-doc-spec-${s.specialization_id}`;
                      return (
                        <label
                          key={s.specialization_id}
                          htmlFor={checkboxId}
                          className="inline-flex cursor-pointer items-center gap-1.5 rounded border border-slate-200 px-2.5 py-1 text-xs"
                        >
                          <input
                            id={checkboxId}
                            name={`drawer_doc_specialization_${s.specialization_id}`}
                            type="checkbox"
                            checked={draftSpecIds.includes(s.specialization_id)}
                            onChange={() =>
                              setDraftSpecIds((prev) => toggleId(prev, s.specialization_id))
                            }
                          />
                          <span>{s.specialization_name}</span>
                          {s.source_type === "HospitalLocal" && (
                            <span className="rounded bg-indigo-50 px-1 text-[10px] text-indigo-700">
                              Local
                            </span>
                          )}
                        </label>
                      );
                    });
                  })()}
                </div>
              ) : detailQuery.data.specializations.length > 0 ? (
                <div className="mt-2.5 flex flex-wrap gap-1.5">
                  {detailQuery.data.specializations.map((s) => (
                    <SemanticBadge key={s.specialization_id} tone="success" showDot={false}>
                      {s.specialization_name}
                    </SemanticBadge>
                  ))}
                </div>
              ) : (
                <p className="mt-2 text-xs text-slate-500">No specializations assigned.</p>
              )}
            </div>

            {/* Recurring Weekly Schedule Summary */}
            <div className="rounded-lg border border-slate-200 bg-white p-4">
              <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-700">
                Recurring Weekly Schedule
              </h4>
              {detailQuery.data.working_hours.length === 0 ? (
                <p className="mt-2 text-xs text-slate-500">
                  No weekly working hours configured yet. Configure schedules in Doctor Schedules.
                </p>
              ) : (
                <div className="mt-2.5 space-y-1.5">
                  {detailQuery.data.working_hours.map((wh) => (
                    <div
                      key={wh.working_hour_id}
                      className="flex items-center justify-between rounded border border-slate-100 bg-slate-50/70 px-3 py-1.5 text-xs"
                    >
                      <span className="font-semibold text-slate-800">
                        {WEEKDAY_NAMES[wh.day_of_week] ?? `Day ${wh.day_of_week}`}
                      </span>
                      <span className="font-mono text-slate-600">
                        {wh.start_time.slice(0, 5)} – {wh.end_time.slice(0, 5)}
                      </span>
                      <SemanticBadge tone={wh.is_active ? "success" : "neutral"}>
                        {wh.is_active ? "Active" : "Paused"}
                      </SemanticBadge>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        ) : null}
      </DetailDrawer>

      {/* Status Confirmation Dialog */}
      <ConfirmDialog
        open={statusConfirm !== null}
        title={
          statusConfirm?.nextStatus === "Active"
            ? `Activate ${statusConfirm.doctor.full_name}?`
            : `Deactivate ${statusConfirm?.doctor.full_name ?? "Doctor"}?`
        }
        description={
          statusConfirm?.nextStatus === "Active"
            ? "Activating this doctor makes them eligible for hospital scheduling and appointment booking."
            : "Deactivating pauses this doctor's active membership in this hospital without deleting historical clinical records."
        }
        confirmLabel={statusConfirm?.nextStatus === "Active" ? "Activate Doctor" : "Deactivate"}
        tone={statusConfirm?.nextStatus === "Active" ? "primary" : "warning"}
        pending={statusMutation.isPending}
        onCancel={() => setStatusConfirm(null)}
        onConfirm={() => {
          if (statusConfirm) {
            statusMutation.mutate({
              doctorId: statusConfirm.doctor.doctor_id,
              nextStatus: statusConfirm.nextStatus,
            });
          }
        }}
      />
    </div>
  );
}
