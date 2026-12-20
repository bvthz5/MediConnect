import type {
  DoctorStatus,
  PlatformDoctorAffiliationItem,
  PlatformDoctorSummary,
  PlatformHospitalSummary,
} from "@mediconnect/shared-types";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { AdminIcon } from "../../../components/AdminIcon";
import {
  ConfirmDialog,
  DetailDrawer,
  EmptyState,
  ErrorState,
  FilterBar,
  formatDateTime,
  formatNumber,
  FormModal,
  PaginationBar,
  SemanticBadge,
  SortableHeader,
  TableSkeleton,
} from "../components/PlatformPrimitives";
import { useToast } from "../components/ToastProvider";
import {
  activateClinicalDoctor,
  addClinicalDoctorAffiliation,
  blockClinicalDoctorLogin,
  createClinicalDoctor,
  deactivateClinicalDoctor,
  extractPlatformError,
  fetchClinicalDepartments,
  fetchClinicalDoctorDetail,
  fetchClinicalDoctors,
  fetchPlatformSpecializations,
  platformKeys,
  removeClinicalDoctorAffiliation,
  replaceClinicalDoctorDepartments,
  replaceClinicalDoctorSpecializations,
  restoreClinicalDoctor,
  suspendClinicalDoctor,
  updateClinicalDoctor,
  updateClinicalDoctorAffiliation,
} from "../platformApi";

const WEEKDAYS = ["", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"] as const;

type DoctorActionMode = "activate" | "deactivate" | "suspend" | "block_login" | "restore";

export function ClinicalDoctorsTab({
  selectedHospitalId,
  selectedHospital,
  hospitals,
}: {
  selectedHospitalId: number | null;
  selectedHospital: PlatformHospitalSummary | null;
  hospitals: PlatformHospitalSummary[];
}) {
  const queryClient = useQueryClient();
  const { pushToast } = useToast();

  // Directory filters
  const [search, setSearch] = useState("");
  const [doctorStatusFilter, setDoctorStatusFilter] = useState("");
  const [accountStatusFilter, setAccountStatusFilter] = useState("");
  const [departmentFilter, setDepartmentFilter] = useState("");
  const [specializationFilter, setSpecializationFilter] = useState("");
  const [sortBy, setSortBy] = useState<"last_name" | "doctor_status" | "created_at">("last_name");
  const [sortDir, setSortDir] = useState<"asc" | "desc">("asc");
  const [page, setPage] = useState(1);

  // Selected doctor detail drawer
  const [detailDoctorId, setDetailDoctorId] = useState<number | null>(null);

  // Create / Edit Doctor modal
  const [createOpen, setCreateOpen] = useState(false);
  const [editingDoc, setEditingDoc] = useState<PlatformDoctorSummary | null>(null);
  const [firstName, setFirstName] = useState("");
  const [lastName, setLastName] = useState("");
  const [regNo, setRegNo] = useState("");
  const [profileSummary, setProfileSummary] = useState("");
  const [workEmail, setWorkEmail] = useState("");
  const [entraOid, setEntraOid] = useState("");
  const [isOnlineEnabled, setIsOnlineEnabled] = useState(false);
  const [initialStatus, setInitialStatus] = useState<DoctorStatus>("Pending");
  const [createHospitalId, setCreateHospitalId] = useState("");
  const [selectedDeptIds, setSelectedDeptIds] = useState<number[]>([]);
  const [selectedSpecIds, setSelectedSpecIds] = useState<number[]>([]);

  // Assignment modals inside detail drawer
  const [affModalOpen, setAffModalOpen] = useState(false);
  const [affHospitalId, setAffHospitalId] = useState("");
  const [affStatus, setAffStatus] = useState<DoctorStatus>("Active");
  const [affOnline, setAffOnline] = useState(false);

  const [deptAssignHospitalId, setDeptAssignHospitalId] = useState<number | null>(null);
  const [deptAssignIds, setDeptAssignIds] = useState<number[]>([]);

  const [specAssignOpen, setSpecAssignOpen] = useState(false);
  const [specAssignIds, setSpecAssignIds] = useState<number[]>([]);

  // Lifecycle confirm dialog
  const [lifecycleConfirm, setLifecycleConfirm] = useState<{
    doctor: PlatformDoctorSummary;
    mode: DoctorActionMode;
  } | null>(null);

  const [removeAffConfirm, setRemoveAffConfirm] = useState<{
    doctorId: number;
    affiliation: PlatformDoctorAffiliationItem;
  } | null>(null);

  const doctorParams: Record<string, string> = {
    page: String(page),
    page_size: "15",
    sort_by: sortBy,
    sort_dir: sortDir,
  };
  if (selectedHospitalId !== null) doctorParams.hospital_id = String(selectedHospitalId);
  if (departmentFilter) doctorParams.department_id = departmentFilter;
  if (specializationFilter) doctorParams.specialization_id = specializationFilter;
  if (doctorStatusFilter) doctorParams.doctor_status = doctorStatusFilter;
  if (accountStatusFilter) doctorParams.account_status = accountStatusFilter;
  if (search.trim()) doctorParams.search = search.trim();

  const listQuery = useQuery({
    queryKey: platformKeys.clinicalDoctors(doctorParams),
    queryFn: () => fetchClinicalDoctors(doctorParams),
  });

  const detailQuery = useQuery({
    queryKey: platformKeys.clinicalDoctorDetail(detailDoctorId ?? 0),
    queryFn: () => fetchClinicalDoctorDetail(detailDoctorId ?? 0),
    enabled: detailDoctorId !== null,
  });

  // Fetch departments for filter & assignment modals
  const activeDeptScopeHospital =
    deptAssignHospitalId ?? (createOpen && createHospitalId ? Number(createHospitalId) : selectedHospitalId);
  const departmentsLookupQuery = useQuery({
    queryKey: platformKeys.clinicalDepartments({
      page: "1",
      page_size: "100",
      ...(activeDeptScopeHospital ? { hospital_id: String(activeDeptScopeHospital) } : {}),
    }),
    queryFn: () =>
      fetchClinicalDepartments({
        page: "1",
        page_size: "100",
        ...(activeDeptScopeHospital ? { hospital_id: String(activeDeptScopeHospital) } : {}),
      }),
  });

  const specializationsLookupQuery = useQuery({
    queryKey: platformKeys.specializations({ page: "1", page_size: "100" }),
    queryFn: () => fetchPlatformSpecializations({ page: "1", page_size: "100" }),
  });

  const invalidate = async (doctorId?: number) => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: platformKeys.clinicalDoctorsAll }),
      queryClient.invalidateQueries({ queryKey: platformKeys.clinicalDepartmentsAll }),
      queryClient.invalidateQueries({ queryKey: platformKeys.hospitalsAll }),
      queryClient.invalidateQueries({ queryKey: platformKeys.dashboardAll }),
      queryClient.invalidateQueries({ queryKey: platformKeys.usersAll }),
      ...(selectedHospitalId
        ? [
            queryClient.invalidateQueries({
              queryKey: platformKeys.hospitalDetail(selectedHospitalId),
            }),
          ]
        : []),
      ...(doctorId
        ? [queryClient.invalidateQueries({ queryKey: platformKeys.clinicalDoctorDetail(doctorId) })]
        : []),
    ]);
  };

  // Mutations
  const createMutation = useMutation({
    mutationFn: () =>
      createClinicalDoctor({
        first_name: firstName.trim(),
        last_name: lastName.trim(),
        professional_registration_no: regNo.trim(),
        profile_summary: profileSummary.trim() || null,
        work_email: workEmail.trim(),
        external_subject_id: entraOid.trim() || null,
        is_online_enabled: isOnlineEnabled,
        doctor_status: initialStatus,
        hospital_id: createHospitalId ? Number(createHospitalId) : null,
        department_ids: createHospitalId ? selectedDeptIds : [],
        specialization_ids: selectedSpecIds,
      }),
    onSuccess: async (created) => {
      await invalidate(created.doctor_id);
      setCreateOpen(false);
      pushToast({
        tone: "success",
        title: "Doctor profile created",
        description: `${created.display_name} (${created.professional_registration_no}) provisioned.`,
      });
    },
  });

  const editMutation = useMutation({
    mutationFn: (doctorId: number) =>
      updateClinicalDoctor(doctorId, {
        first_name: firstName.trim(),
        last_name: lastName.trim(),
        professional_registration_no: regNo.trim(),
        profile_summary: profileSummary.trim() || null,
        is_online_enabled: isOnlineEnabled,
      }),
    onSuccess: async (updated) => {
      await invalidate(updated.doctor_id);
      setEditingDoc(null);
      pushToast({
        tone: "success",
        title: "Doctor profile updated",
        description: `Saved changes to ${updated.display_name}.`,
      });
    },
  });

  const lifecycleMutation = useMutation({
    mutationFn: ({
      doctorId,
      mode,
      reason,
    }: {
      doctorId: number;
      mode: DoctorActionMode;
      reason?: string;
    }) => {
      if (mode === "activate") return activateClinicalDoctor(doctorId, selectedHospitalId ?? undefined);
      if (mode === "deactivate") return deactivateClinicalDoctor(doctorId, selectedHospitalId ?? undefined);
      if (mode === "suspend") return suspendClinicalDoctor(doctorId, { reason });
      if (mode === "block_login") return blockClinicalDoctorLogin(doctorId, { reason });
      return restoreClinicalDoctor(doctorId);
    },
    onSuccess: async (updated, vars) => {
      await invalidate(updated.doctor_id);
      setLifecycleConfirm(null);
      pushToast({
        tone: "success",
        title: `Doctor ${vars.mode.replace("_", " ")} completed`,
        description: `${updated.display_name}: profile ${updated.doctor_status}, account ${updated.account_status}.`,
      });
    },
    onError: (err) => {
      pushToast({
        tone: "error",
        title: "Action blocked",
        description: extractPlatformError(err, "Unable to update doctor status."),
      });
    },
  });

  const addAffMutation = useMutation({
    mutationFn: (doctorId: number) =>
      addClinicalDoctorAffiliation(doctorId, {
        hospital_id: Number(affHospitalId),
        doctor_status: affStatus,
        is_online_enabled: affOnline,
      }),
    onSuccess: async (updated) => {
      await invalidate(updated.doctor_id);
      setAffModalOpen(false);
      setAffHospitalId("");
      pushToast({
        tone: "success",
        title: "Hospital affiliation added",
        description: `${updated.display_name} linked without duplicating doctor profile.`,
      });
    },
  });

  const updateAffMutation = useMutation({
    mutationFn: ({
      doctorId,
      hospitalId,
      status,
      isOnline,
      membershipActive,
    }: {
      doctorId: number;
      hospitalId: number;
      status?: DoctorStatus;
      isOnline?: boolean;
      membershipActive?: boolean;
    }) =>
      updateClinicalDoctorAffiliation(doctorId, hospitalId, {
        doctor_status: status,
        is_online_enabled: isOnline,
        membership_active: membershipActive,
      }),
    onSuccess: async (updated) => {
      await invalidate(updated.doctor_id);
      pushToast({ tone: "success", title: "Hospital affiliation updated" });
    },
    onError: (err) => {
      pushToast({
        tone: "error",
        title: "Update failed",
        description: extractPlatformError(err, "Unable to update affiliation."),
      });
    },
  });

  const removeAffMutation = useMutation({
    mutationFn: ({ doctorId, hospitalId }: { doctorId: number; hospitalId: number }) =>
      removeClinicalDoctorAffiliation(doctorId, hospitalId),
    onSuccess: async (updated) => {
      await invalidate(updated.doctor_id);
      setRemoveAffConfirm(null);
      pushToast({ tone: "success", title: "Hospital affiliation removed" });
    },
  });

  const saveDeptsMutation = useMutation({
    mutationFn: ({
      doctorId,
      hospitalId,
      departmentIds,
    }: {
      doctorId: number;
      hospitalId: number;
      departmentIds: number[];
    }) => replaceClinicalDoctorDepartments(doctorId, hospitalId, departmentIds),
    onSuccess: async (updated) => {
      await invalidate(updated.doctor_id);
      setDeptAssignHospitalId(null);
      pushToast({ tone: "success", title: "Department assignments updated" });
    },
  });

  const saveSpecsMutation = useMutation({
    mutationFn: ({
      doctorId,
      specializationIds,
    }: {
      doctorId: number;
      specializationIds: number[];
    }) => replaceClinicalDoctorSpecializations(doctorId, specializationIds),
    onSuccess: async (updated) => {
      await invalidate(updated.doctor_id);
      setSpecAssignOpen(false);
      pushToast({ tone: "success", title: "Clinical specializations updated" });
    },
  });

  const openCreateModal = () => {
    createMutation.reset();
    setFirstName("");
    setLastName("");
    setRegNo("");
    setProfileSummary("");
    setWorkEmail("");
    setEntraOid("");
    setIsOnlineEnabled(false);
    setInitialStatus("Active");
    setCreateHospitalId(selectedHospitalId ? String(selectedHospitalId) : "");
    setSelectedDeptIds([]);
    setSelectedSpecIds([]);
    setCreateOpen(true);
  };

  const openEditModal = (doc: PlatformDoctorSummary) => {
    editMutation.reset();
    setFirstName(doc.first_name);
    setLastName(doc.last_name);
    setRegNo(doc.professional_registration_no);
    setProfileSummary(doc.profile_summary ?? "");
    setIsOnlineEnabled(doc.is_online_enabled);
    setEditingDoc(doc);
  };

  const toggleSort = (col: "last_name" | "doctor_status" | "created_at") => {
    if (sortBy === col) setSortDir((d) => (d === "asc" ? "desc" : "asc"));
    else {
      setSortBy(col);
      setSortDir("asc");
    }
    setPage(1);
  };

  const data = listQuery.data;
  const detail = detailQuery.data;
  const lookupDepartments = departmentsLookupQuery.data?.items ?? [];
  const lookupSpecializations = specializationsLookupQuery.data?.items ?? [];
  const hasFilters = Boolean(
    search.trim() || doctorStatusFilter || accountStatusFilter || departmentFilter || specializationFilter,
  );

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2 text-xs text-slate-600">
          <span>
            Doctors directory:{" "}
            <strong className="text-slate-900">
              {selectedHospital ? selectedHospital.hospital_name : "All Hospitals"}
            </strong>
          </span>
          {data && (
            <span className="rounded-md bg-slate-100 px-2 py-0.5 font-medium tabular-nums text-slate-700">
              {formatNumber(data.active_count)} active · {formatNumber(data.pending_count)} pending ·{" "}
              {formatNumber(data.inactive_count)} inactive
            </span>
          )}
        </div>
        <button
          type="button"
          onClick={openCreateModal}
          className="inline-flex items-center gap-1.5 rounded-md bg-indigo-700 px-3.5 py-1.5 text-xs font-semibold text-white shadow-xs hover:bg-indigo-800"
        >
          <AdminIcon name="plus" className="h-3.5 w-3.5" />
          Add Doctor Profile
        </button>
      </div>

      <FilterBar
        searchValue={search}
        onSearchChange={(val) => {
          setSearch(val);
          setPage(1);
        }}
        searchLabel="Search doctors"
        searchPlaceholder="Search by doctor name, registration #, email, or Entra OID..."
        hasActiveFilters={hasFilters}
        onReset={() => {
          setSearch("");
          setDoctorStatusFilter("");
          setAccountStatusFilter("");
          setDepartmentFilter("");
          setSpecializationFilter("");
          setPage(1);
        }}
      >
        <select
          aria-label="Filter doctors by clinical status"
          value={doctorStatusFilter}
          onChange={(e) => {
            setDoctorStatusFilter(e.target.value);
            setPage(1);
          }}
          className="rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700"
        >
          <option value="">All doctor statuses</option>
          <option value="Active">Active</option>
          <option value="Pending">Pending</option>
          <option value="Inactive">Inactive</option>
        </select>
        <select
          aria-label="Filter doctors by account status"
          value={accountStatusFilter}
          onChange={(e) => {
            setAccountStatusFilter(e.target.value);
            setPage(1);
          }}
          className="rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700"
        >
          <option value="">All login accounts</option>
          <option value="Active">Account Active</option>
          <option value="Pending">Account Pending</option>
          <option value="Disabled">Account Blocked / Disabled</option>
        </select>
        {selectedHospital && (
          <select
            aria-label="Filter doctors by department"
            value={departmentFilter}
            onChange={(e) => {
              setDepartmentFilter(e.target.value);
              setPage(1);
            }}
            className="rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700"
          >
            <option value="">All departments</option>
            {lookupDepartments.map((d) => (
              <option key={d.department_id} value={String(d.department_id)}>
                {d.department_name}
              </option>
            ))}
          </select>
        )}
        <select
          aria-label="Filter doctors by specialization"
          value={specializationFilter}
          onChange={(e) => {
            setSpecializationFilter(e.target.value);
            setPage(1);
          }}
          className="rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700"
        >
          <option value="">All specializations</option>
          {lookupSpecializations.map((s) => (
            <option key={s.specialization_id} value={String(s.specialization_id)}>
              {s.specialization_name}
            </option>
          ))}
        </select>
      </FilterBar>

      {listQuery.isLoading ? (
        <TableSkeleton rows={6} cols={6} />
      ) : listQuery.isError ? (
        <ErrorState
          title="Unable to load doctors"
          description={extractPlatformError(listQuery.error, "Failed to load doctor directory.")}
          onRetry={() => void listQuery.refetch()}
        />
      ) : !data || data.items.length === 0 ? (
        <EmptyState
          icon="stethoscope"
          title={hasFilters ? "No matching doctors" : "No doctors registered"}
          description={
            selectedHospital
              ? `No doctors are affiliated with ${selectedHospital.hospital_name}. Create a doctor profile or affiliate an existing doctor from All Hospitals.`
              : "Add a doctor profile to configure hospital affiliations, departments, and clinical specializations."
          }
          action={
            hasFilters ? undefined : (
              <button
                type="button"
                onClick={openCreateModal}
                className="inline-flex items-center gap-1.5 rounded-md bg-indigo-700 px-3.5 py-2 text-xs font-semibold text-white hover:bg-indigo-800"
              >
                <AdminIcon name="plus" className="h-3.5 w-3.5" />
                Add Doctor Profile
              </button>
            )
          }
        />
      ) : (
        <div className="overflow-hidden rounded-lg border border-slate-200/90 bg-white shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
              <thead className="bg-slate-50/90">
                <tr>
                  <th className="px-4 py-3">
                    <SortableHeader
                      label="Doctor Profile"
                      active={sortBy === "last_name"}
                      direction={sortDir}
                      onClick={() => toggleSort("last_name")}
                    />
                  </th>
                  <th className="px-4 py-3 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                    Identity Account
                  </th>
                  <th className="px-4 py-3 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                    Hospital Affiliations
                  </th>
                  <th className="px-4 py-3 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                    Depts &amp; Specializations
                  </th>
                  <th className="px-4 py-3">
                    <SortableHeader
                      label="Status"
                      active={sortBy === "doctor_status"}
                      direction={sortDir}
                      onClick={() => toggleSort("doctor_status")}
                    />
                  </th>
                  <th className="px-4 py-3 text-right text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                    Actions
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data.items.map((doc) => (
                  <tr key={doc.doctor_id} className="transition-colors hover:bg-slate-50/70">
                    <td className="px-4 py-3">
                      <button
                        type="button"
                        onClick={() => setDetailDoctorId(doc.doctor_id)}
                        className="text-left font-semibold text-slate-900 hover:text-indigo-700 hover:underline"
                      >
                        {doc.display_name}
                      </button>
                      <p className="mt-0.5 font-mono text-[11px] text-slate-500">
                        Reg: {doc.professional_registration_no}
                      </p>
                    </td>
                    <td className="px-4 py-3">
                      <p className="text-xs text-slate-700">{doc.email || "—"}</p>
                      <div className="mt-1 flex items-center gap-1.5">
                        <SemanticBadge>{doc.account_status}</SemanticBadge>
                        {!doc.identity_linked && (
                          <span className="text-[10px] font-medium text-amber-700">
                            Unlinked OID
                          </span>
                        )}
                      </div>
                    </td>
                    <td className="px-4 py-3 text-xs">
                      {doc.affiliations.length === 0 ? (
                        <span className="text-slate-400">No hospital affiliation</span>
                      ) : (
                        <div className="space-y-1">
                          {doc.affiliations.slice(0, 2).map((a) => (
                            <div key={a.hospital_id} className="flex items-center gap-1.5">
                              <span className="font-medium text-slate-800">{a.hospital_code}</span>
                              <span className="text-[11px] text-slate-500">({a.doctor_status})</span>
                            </div>
                          ))}
                          {doc.affiliations.length > 2 && (
                            <span className="text-[11px] text-indigo-700">
                              +{doc.affiliations.length - 2} more
                            </span>
                          )}
                        </div>
                      )}
                    </td>
                    <td className="px-4 py-3 text-xs">
                      <p className="max-w-[200px] truncate text-slate-800">
                        {doc.specializations.length > 0
                          ? doc.specializations.map((s) => s.specialization_name).join(", ")
                          : "No specializations"}
                      </p>
                      <p className="mt-0.5 max-w-[200px] truncate text-[11px] text-slate-500">
                        {doc.departments.length > 0
                          ? doc.departments.map((d) => d.department_name).join(", ")
                          : "No departments assigned"}
                      </p>
                    </td>
                    <td className="px-4 py-3">
                      <SemanticBadge>{doc.doctor_status}</SemanticBadge>
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 text-right">
                      <div className="inline-flex items-center gap-1">
                        <button
                          type="button"
                          onClick={() => setDetailDoctorId(doc.doctor_id)}
                          className="rounded-md px-2 py-1 text-xs font-semibold text-indigo-700 hover:bg-indigo-50"
                        >
                          Manage
                        </button>
                        <button
                          type="button"
                          onClick={() => openEditModal(doc)}
                          className="rounded-md px-2 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
                        >
                          Edit
                        </button>
                        {doc.doctor_status === "Active" ? (
                          <button
                            type="button"
                            onClick={() =>
                              setLifecycleConfirm({ doctor: doc, mode: "deactivate" })
                            }
                            className="rounded-md px-2 py-1 text-xs font-medium text-amber-700 hover:bg-amber-50"
                          >
                            Deactivate
                          </button>
                        ) : (
                          <button
                            type="button"
                            onClick={() => setLifecycleConfirm({ doctor: doc, mode: "activate" })}
                            className="rounded-md px-2 py-1 text-xs font-semibold text-emerald-700 hover:bg-emerald-50"
                          >
                            Activate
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
            page={data.page}
            totalPages={data.total_pages}
            total={data.total}
            pageSize={data.page_size}
            onPageChange={setPage}
          />
        </div>
      )}

      {/* DOCTOR DETAIL DRAWER — Clearly separating Profile, Identity, Affiliations, Departments, Specializations, Schedules & History */}
      <DetailDrawer
        open={detailDoctorId !== null}
        title={detail?.display_name ?? `Doctor #${detailDoctorId}`}
        subtitle={detail ? `Reg #${detail.professional_registration_no} · ${detail.email}` : undefined}
        badge={detail ? <SemanticBadge>{detail.doctor_status}</SemanticBadge> : undefined}
        onClose={() => setDetailDoctorId(null)}
        width="xl"
      >
        {detailQuery.isLoading ? (
          <TableSkeleton rows={5} cols={2} />
        ) : detailQuery.isError ? (
          <ErrorState
            title="Unable to load doctor details"
            description={extractPlatformError(detailQuery.error, "Failed to load doctor profile.")}
            onRetry={() => void detailQuery.refetch()}
          />
        ) : detail ? (
          <div className="space-y-5">
            {/* 1. Doctor Professional Profile */}
            <section className="rounded-lg border border-slate-200 bg-white p-4">
              <div className="flex items-center justify-between gap-2">
                <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-600">
                  1. Professional Profile
                </h4>
                <button
                  type="button"
                  onClick={() => openEditModal(detail)}
                  className="text-xs font-semibold text-indigo-700 hover:underline"
                >
                  Edit Profile
                </button>
              </div>
              <dl className="mt-3 grid grid-cols-2 gap-3 text-xs">
                <div>
                  <dt className="text-slate-500">Full Name</dt>
                  <dd className="mt-0.5 font-semibold text-slate-900">{detail.display_name}</dd>
                </div>
                <div>
                  <dt className="text-slate-500">Registration Number</dt>
                  <dd className="mt-0.5 font-mono font-semibold text-slate-900">
                    {detail.professional_registration_no}
                  </dd>
                </div>
                <div>
                  <dt className="text-slate-500">Clinical Profile Status</dt>
                  <dd className="mt-0.5">
                    <SemanticBadge>{detail.doctor_status}</SemanticBadge>
                  </dd>
                </div>
                <div>
                  <dt className="text-slate-500">Telehealth Consultations</dt>
                  <dd className="mt-0.5 font-medium text-slate-800">
                    {detail.is_online_enabled ? "Enabled" : "In-person only"}
                  </dd>
                </div>
                <div className="col-span-2">
                  <dt className="text-slate-500">Profile Summary</dt>
                  <dd className="mt-0.5 text-slate-700">
                    {detail.profile_summary || "No clinical biography recorded."}
                  </dd>
                </div>
              </dl>
            </section>

            {/* 2. Identity Account & Lifecycle Controls */}
            <section className="rounded-lg border border-slate-200 bg-slate-50/70 p-4">
              <div className="flex items-center justify-between gap-2">
                <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-600">
                  2. Identity Account &amp; Login Access
                </h4>
                <SemanticBadge>{detail.account_status}</SemanticBadge>
              </div>
              <dl className="mt-3 grid grid-cols-2 gap-3 text-xs">
                <div>
                  <dt className="text-slate-500">Work Email</dt>
                  <dd className="mt-0.5 font-medium text-slate-900">{detail.email || "—"}</dd>
                </div>
                <div>
                  <dt className="text-slate-500">Identity Provider</dt>
                  <dd className="mt-0.5 font-medium text-slate-900">{detail.identity_provider}</dd>
                </div>
                <div className="col-span-2">
                  <dt className="text-slate-500">Immutable Entra Subject ID</dt>
                  <dd className="mt-0.5 break-all font-mono text-[11px] text-slate-700">
                    {detail.identity_linked
                      ? detail.external_subject_id
                      : "Pending Entra ID linkage (link in People & Access)"}
                  </dd>
                </div>
              </dl>
              <div className="mt-3 flex flex-wrap gap-2 border-t border-slate-200/70 pt-3">
                {detail.doctor_status !== "Active" ? (
                  <button
                    type="button"
                    onClick={() => setLifecycleConfirm({ doctor: detail, mode: "activate" })}
                    className="rounded-md bg-emerald-700 px-2.5 py-1.5 text-xs font-semibold text-white hover:bg-emerald-800"
                  >
                    Activate Profile
                  </button>
                ) : (
                  <button
                    type="button"
                    onClick={() => setLifecycleConfirm({ doctor: detail, mode: "deactivate" })}
                    className="rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-100"
                  >
                    Deactivate Profile
                  </button>
                )}
                <button
                  type="button"
                  onClick={() => setLifecycleConfirm({ doctor: detail, mode: "suspend" })}
                  className="rounded-md border border-amber-300 bg-amber-50 px-2.5 py-1.5 text-xs font-semibold text-amber-800 hover:bg-amber-100"
                >
                  Suspend Affiliations
                </button>
                {detail.account_status !== "Disabled" ? (
                  <button
                    type="button"
                    onClick={() => setLifecycleConfirm({ doctor: detail, mode: "block_login" })}
                    className="rounded-md bg-rose-700 px-2.5 py-1.5 text-xs font-semibold text-white hover:bg-rose-800"
                  >
                    Block Login
                  </button>
                ) : (
                  <button
                    type="button"
                    disabled={!detail.identity_linked}
                    onClick={() => setLifecycleConfirm({ doctor: detail, mode: "restore" })}
                    title={
                      !detail.identity_linked
                        ? "Link a verified Entra OID before restoring login"
                        : undefined
                    }
                    className="rounded-md bg-indigo-700 px-2.5 py-1.5 text-xs font-semibold text-white hover:bg-indigo-800 disabled:opacity-45"
                  >
                    Restore Account &amp; Profile
                  </button>
                )}
              </div>
            </section>

            {/* 3. Hospital Affiliations & Memberships (Multi-Hospital Without Duplication) */}
            <section className="rounded-lg border border-slate-200 bg-white p-4">
              <div className="flex items-center justify-between gap-2">
                <div>
                  <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-600">
                    3. Hospital Affiliations ({detail.affiliations.length})
                  </h4>
                  <p className="mt-0.5 text-[11px] text-slate-500">
                    Shared doctor identity can practice at multiple hospitals via HospitalDoctor
                    affiliations.
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => {
                    addAffMutation.reset();
                    setAffHospitalId("");
                    setAffStatus("Active");
                    setAffOnline(detail.is_online_enabled);
                    setAffModalOpen(true);
                  }}
                  className="inline-flex items-center gap-1 rounded-md border border-indigo-200 bg-indigo-50 px-2.5 py-1 text-xs font-semibold text-indigo-800 hover:bg-indigo-100"
                >
                  <AdminIcon name="plus" className="h-3 w-3" />
                  Add Hospital
                </button>
              </div>
              {detail.affiliations.length === 0 ? (
                <p className="mt-3 text-xs text-slate-500">Not affiliated with any hospital yet.</p>
              ) : (
                <div className="mt-3 space-y-2.5">
                  {detail.affiliations.map((aff) => {
                    const hospDepts = detail.departments.filter(
                      (d) => d.hospital_id === aff.hospital_id,
                    );
                    return (
                      <div
                        key={aff.hospital_id}
                        className="rounded-md border border-slate-200 bg-slate-50/50 p-3 text-xs"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div>
                            <p className="font-semibold text-slate-900">
                              {aff.hospital_name}{" "}
                              <span className="font-mono text-[11px] font-normal text-slate-500">
                                ({aff.hospital_code})
                              </span>
                            </p>
                            <p className="mt-0.5 text-[11px] text-slate-500">
                              Membership: {aff.membership_active ? "Active" : "Inactive"} ·
                              Telehealth: {aff.is_online_enabled ? "On" : "Off"}
                            </p>
                          </div>
                          <SemanticBadge>{aff.doctor_status}</SemanticBadge>
                        </div>

                        <div className="mt-2 text-[11px] text-slate-600">
                          <span className="font-semibold text-slate-700">Departments: </span>
                          {hospDepts.length > 0
                            ? hospDepts.map((d) => d.department_name).join(", ")
                            : "None assigned"}
                        </div>

                        <div className="mt-2.5 flex flex-wrap items-center gap-2 border-t border-slate-200/70 pt-2">
                          <button
                            type="button"
                            onClick={() => {
                              saveDeptsMutation.reset();
                              setDeptAssignIds(hospDepts.map((d) => d.department_id));
                              setDeptAssignHospitalId(aff.hospital_id);
                            }}
                            className="rounded px-2 py-1 text-[11px] font-semibold text-indigo-700 hover:bg-indigo-50"
                          >
                            Assign Departments
                          </button>
                          <button
                            type="button"
                            onClick={() =>
                              updateAffMutation.mutate({
                                doctorId: detail.doctor_id,
                                hospitalId: aff.hospital_id,
                                status: aff.doctor_status === "Active" ? "Inactive" : "Active",
                              })
                            }
                            className="rounded px-2 py-1 text-[11px] font-medium text-amber-700 hover:bg-amber-50"
                          >
                            {aff.doctor_status === "Active" ? "Set Inactive" : "Set Active"}
                          </button>
                          <button
                            type="button"
                            onClick={() => {
                              removeAffMutation.reset();
                              setRemoveAffConfirm({ doctorId: detail.doctor_id, affiliation: aff });
                            }}
                            className="rounded px-2 py-1 text-[11px] font-medium text-rose-700 hover:bg-rose-50"
                          >
                            Remove
                          </button>
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </section>

            {/* 4. Specializations */}
            <section className="rounded-lg border border-slate-200 bg-white p-4">
              <div className="flex items-center justify-between gap-2">
                <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-600">
                  4. Clinical Specializations ({detail.specializations.length})
                </h4>
                <button
                  type="button"
                  onClick={() => {
                    saveSpecsMutation.reset();
                    setSpecAssignIds(detail.specializations.map((s) => s.specialization_id));
                    setSpecAssignOpen(true);
                  }}
                  className="text-xs font-semibold text-indigo-700 hover:underline"
                >
                  Assign Specializations
                </button>
              </div>
              {detail.specializations.length === 0 ? (
                <p className="mt-2 text-xs text-slate-500">No specializations assigned.</p>
              ) : (
                <div className="mt-2.5 flex flex-wrap gap-1.5">
                  {detail.specializations.map((s) => (
                    <SemanticBadge key={s.specialization_id} tone="info" showDot={false}>
                      {s.specialization_name}
                    </SemanticBadge>
                  ))}
                </div>
              )}
            </section>

            {/* 5. Schedules & Appointments Metadata (Zero Clinical PHI) */}
            <section className="rounded-lg border border-slate-200 bg-white p-4">
              <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-600">
                5. Schedules &amp; Appointment Activity (Aggregate Metadata)
              </h4>
              <div className="mt-3 grid grid-cols-3 gap-2 text-center text-xs">
                <div className="rounded border border-slate-100 bg-slate-50/70 p-2.5">
                  <p className="text-[11px] text-slate-500">Total Slots</p>
                  <p className="mt-0.5 text-base font-semibold tabular-nums text-slate-900">
                    {formatNumber(detail.schedule_summary.total_slots)}
                  </p>
                </div>
                <div className="rounded border border-slate-100 bg-slate-50/70 p-2.5">
                  <p className="text-[11px] text-slate-500">Booked Appts</p>
                  <p className="mt-0.5 text-base font-semibold tabular-nums text-teal-800">
                    {formatNumber(detail.schedule_summary.booked_appointments)}
                  </p>
                </div>
                <div className="rounded border border-slate-100 bg-slate-50/70 p-2.5">
                  <p className="text-[11px] text-slate-500">Completed</p>
                  <p className="mt-0.5 text-base font-semibold tabular-nums text-slate-900">
                    {formatNumber(detail.schedule_summary.completed_appointments)}
                  </p>
                </div>
              </div>
              {detail.working_hours.length > 0 && (
                <div className="mt-3">
                  <p className="text-[11px] font-semibold text-slate-600">Recurring Working Hours</p>
                  <ul className="mt-1.5 space-y-1 text-xs text-slate-700">
                    {detail.working_hours.map((wh) => (
                      <li key={wh.working_hour_id} className="flex justify-between">
                        <span>
                          {wh.hospital_name} · {WEEKDAYS[wh.day_of_week] ?? `Day ${wh.day_of_week}`}
                        </span>
                        <span className="font-mono">
                          {wh.start_time.slice(0, 5)} – {wh.end_time.slice(0, 5)}
                        </span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
              {detail.leaves.length > 0 && (
                <div className="mt-3">
                  <p className="text-[11px] font-semibold text-slate-600">Recorded Leaves</p>
                  <ul className="mt-1.5 space-y-1 text-xs text-slate-700">
                    {detail.leaves.map((lv) => (
                      <li key={lv.leave_id} className="flex justify-between">
                        <span>{lv.hospital_name}</span>
                        <span className="tabular-nums">
                          {lv.start_date} to {lv.end_date}
                        </span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </section>

            {/* 6. Administrative Audit History */}
            <section className="rounded-lg border border-slate-200 bg-white p-4">
              <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-600">
                Administrative History ({detail.audit_history.length})
              </h4>
              {detail.audit_history.length === 0 ? (
                <p className="mt-2 text-xs text-slate-500">No audit events recorded.</p>
              ) : (
                <ul className="mt-3 divide-y divide-slate-100">
                  {detail.audit_history.slice(0, 10).map((ev) => (
                    <li key={ev.audit_event_id} className="py-2 text-xs">
                      <div className="flex justify-between gap-2">
                        <span className="font-semibold text-slate-900">{ev.event_type}</span>
                        <span className="tabular-nums text-[11px] text-slate-400">
                          {formatDateTime(ev.occurred_at)}
                        </span>
                      </div>
                      <p className="mt-0.5 text-slate-600">{ev.event_summary}</p>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          </div>
        ) : null}
      </DetailDrawer>

      {/* CREATE DOCTOR MODAL */}
      <FormModal
        open={createOpen}
        title="Add Doctor Profile"
        description="Creates one global Doctor profile linked to a workforce EntraID identity and optional initial hospital affiliation."
        size="lg"
        errorMessage={
          createMutation.isError
            ? extractPlatformError(createMutation.error, "Unable to create doctor profile.")
            : null
        }
        onClose={() => setCreateOpen(false)}
      >
        <form
          onSubmit={(e) => {
            e.preventDefault();
            createMutation.mutate();
          }}
          className="space-y-4"
        >
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label htmlFor="doc_first" className="block text-xs font-semibold text-slate-700">
                First Name <span className="text-rose-600">*</span>
              </label>
              <input
                id="doc_first"
                required
                value={firstName}
                onChange={(e) => setFirstName(e.target.value)}
                className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label htmlFor="doc_last" className="block text-xs font-semibold text-slate-700">
                Last Name <span className="text-rose-600">*</span>
              </label>
              <input
                id="doc_last"
                required
                value={lastName}
                onChange={(e) => setLastName(e.target.value)}
                className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label htmlFor="doc_reg" className="block text-xs font-semibold text-slate-700">
                Medical Registration # <span className="text-rose-600">*</span>
              </label>
              <input
                id="doc_reg"
                required
                minLength={2}
                value={regNo}
                onChange={(e) => setRegNo(e.target.value)}
                placeholder="e.g. MCI-2026-1042"
                className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 font-mono text-sm"
              />
            </div>
            <div>
              <label htmlFor="doc_status" className="block text-xs font-semibold text-slate-700">
                Initial Profile Status
              </label>
              <select
                id="doc_status"
                value={initialStatus}
                onChange={(e) => setInitialStatus(e.target.value as DoctorStatus)}
                className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm"
              >
                <option value="Active">Active</option>
                <option value="Pending">Pending</option>
                <option value="Inactive">Inactive</option>
              </select>
            </div>
          </div>

          <div className="rounded-md border border-slate-200 bg-slate-50/70 p-3.5">
            <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-600">
              Identity Account (Microsoft Entra ID Workforce)
            </p>
            <div className="mt-2.5 grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <label htmlFor="doc_email" className="block text-xs font-semibold text-slate-700">
                  Work Email <span className="text-rose-600">*</span>
                </label>
                <input
                  id="doc_email"
                  type="email"
                  required
                  value={workEmail}
                  onChange={(e) => setWorkEmail(e.target.value)}
                  className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label htmlFor="doc_oid" className="block text-xs font-semibold text-slate-700">
                  Entra Object ID (optional)
                </label>
                <input
                  id="doc_oid"
                  value={entraOid}
                  onChange={(e) => setEntraOid(e.target.value)}
                  placeholder="Leave blank for Pending link"
                  className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 font-mono text-xs"
                />
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label htmlFor="doc_hospital" className="block text-xs font-semibold text-slate-700">
                Initial Hospital Affiliation
              </label>
              <select
                id="doc_hospital"
                value={createHospitalId}
                onChange={(e) => {
                  setCreateHospitalId(e.target.value);
                  setSelectedDeptIds([]);
                }}
                className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm"
              >
                <option value="">No hospital affiliation yet</option>
                {hospitals.map((h) => (
                  <option key={h.hospital_id} value={h.hospital_id}>
                    {h.hospital_name} ({h.hospital_code})
                  </option>
                ))}
              </select>
            </div>
            <div className="flex items-end pb-2">
              <label className="inline-flex items-center gap-2 text-xs font-medium text-slate-700">
                <input
                  type="checkbox"
                  checked={isOnlineEnabled}
                  onChange={(e) => setIsOnlineEnabled(e.target.checked)}
                  className="h-4 w-4 rounded border-slate-300 text-indigo-700"
                />
                Enable online telehealth consultations
              </label>
            </div>
          </div>

          {createHospitalId && lookupDepartments.length > 0 && (
            <div>
              <p className="text-xs font-semibold text-slate-700">Assign Hospital Departments</p>
              <div className="mt-1.5 flex max-h-28 flex-wrap gap-2 overflow-y-auto rounded-md border border-slate-200 p-2.5">
                {lookupDepartments
                  .filter((d) => String(d.hospital_id) === createHospitalId)
                  .map((d) => {
                    const checked = selectedDeptIds.includes(d.department_id);
                    return (
                      <label
                        key={d.department_id}
                        className="inline-flex items-center gap-1.5 rounded border border-slate-200 bg-slate-50 px-2 py-1 text-xs"
                      >
                        <input
                          type="checkbox"
                          checked={checked}
                          onChange={() =>
                            setSelectedDeptIds((prev) =>
                              checked
                                ? prev.filter((id) => id !== d.department_id)
                                : [...prev, d.department_id],
                            )
                          }
                        />
                        {d.department_name}
                      </label>
                    );
                  })}
              </div>
            </div>
          )}

          {lookupSpecializations.length > 0 && (
            <div>
              <p className="text-xs font-semibold text-slate-700">Clinical Specializations</p>
              <div className="mt-1.5 flex max-h-28 flex-wrap gap-2 overflow-y-auto rounded-md border border-slate-200 p-2.5">
                {lookupSpecializations.map((s) => {
                  const checked = selectedSpecIds.includes(s.specialization_id);
                  return (
                    <label
                      key={s.specialization_id}
                      className="inline-flex items-center gap-1.5 rounded border border-slate-200 bg-slate-50 px-2 py-1 text-xs"
                    >
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={() =>
                          setSelectedSpecIds((prev) =>
                            checked
                              ? prev.filter((id) => id !== s.specialization_id)
                              : [...prev, s.specialization_id],
                          )
                        }
                      />
                      {s.specialization_name}
                    </label>
                  );
                })}
              </div>
            </div>
          )}

          <div>
            <label htmlFor="doc_summary" className="block text-xs font-semibold text-slate-700">
              Profile Summary
            </label>
            <textarea
              id="doc_summary"
              rows={2}
              maxLength={1000}
              value={profileSummary}
              onChange={(e) => setProfileSummary(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
            />
          </div>

          <div className="flex justify-end gap-2 border-t border-slate-100 pt-4">
            <button
              type="button"
              onClick={() => setCreateOpen(false)}
              className="rounded-md border border-slate-300 px-4 py-2 text-xs font-semibold text-slate-700"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={createMutation.isPending}
              className="rounded-md bg-indigo-700 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-800 disabled:opacity-50"
            >
              {createMutation.isPending ? "Creating..." : "Create Doctor Profile"}
            </button>
          </div>
        </form>
      </FormModal>

      {/* EDIT DOCTOR PROFILE MODAL */}
      <FormModal
        open={editingDoc !== null}
        title="Edit Doctor Professional Profile"
        description={editingDoc ? `Updating ${editingDoc.display_name}.` : undefined}
        errorMessage={
          editMutation.isError
            ? extractPlatformError(editMutation.error, "Unable to update doctor profile.")
            : null
        }
        onClose={() => setEditingDoc(null)}
      >
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (!editingDoc) return;
            editMutation.mutate(editingDoc.doctor_id);
          }}
          className="space-y-4"
        >
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label htmlFor="edit_doc_first" className="block text-xs font-semibold text-slate-700">
                First Name
              </label>
              <input
                id="edit_doc_first"
                required
                value={firstName}
                onChange={(e) => setFirstName(e.target.value)}
                className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label htmlFor="edit_doc_last" className="block text-xs font-semibold text-slate-700">
                Last Name
              </label>
              <input
                id="edit_doc_last"
                required
                value={lastName}
                onChange={(e) => setLastName(e.target.value)}
                className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
          </div>
          <div>
            <label htmlFor="edit_doc_reg" className="block text-xs font-semibold text-slate-700">
              Registration Number
            </label>
            <input
              id="edit_doc_reg"
              required
              value={regNo}
              onChange={(e) => setRegNo(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 font-mono text-sm"
            />
          </div>
          <div>
            <label htmlFor="edit_doc_sum" className="block text-xs font-semibold text-slate-700">
              Profile Summary
            </label>
            <textarea
              id="edit_doc_sum"
              rows={3}
              value={profileSummary}
              onChange={(e) => setProfileSummary(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <label className="inline-flex items-center gap-2 text-xs font-medium text-slate-700">
            <input
              type="checkbox"
              checked={isOnlineEnabled}
              onChange={(e) => setIsOnlineEnabled(e.target.checked)}
              className="h-4 w-4 rounded border-slate-300 text-indigo-700"
            />
            Online telehealth enabled globally
          </label>
          <div className="flex justify-end gap-2 border-t border-slate-100 pt-4">
            <button
              type="button"
              onClick={() => setEditingDoc(null)}
              className="rounded-md border border-slate-300 px-4 py-2 text-xs font-semibold text-slate-700"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={editMutation.isPending}
              className="rounded-md bg-indigo-700 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-800 disabled:opacity-50"
            >
              {editMutation.isPending ? "Saving..." : "Save Profile"}
            </button>
          </div>
        </form>
      </FormModal>

      {/* ADD HOSPITAL AFFILIATION MODAL */}
      <FormModal
        open={affModalOpen && detail !== undefined}
        title="Add Hospital Affiliation"
        description={
          detail
            ? `Affiliate ${detail.display_name} with another hospital using their existing shared identity.`
            : undefined
        }
        errorMessage={
          addAffMutation.isError
            ? extractPlatformError(addAffMutation.error, "Unable to add affiliation.")
            : null
        }
        onClose={() => setAffModalOpen(false)}
      >
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (!detail) return;
            addAffMutation.mutate(detail.doctor_id);
          }}
          className="space-y-4"
        >
          <div>
            <label htmlFor="aff_hosp" className="block text-xs font-semibold text-slate-700">
              Hospital <span className="text-rose-600">*</span>
            </label>
            <select
              id="aff_hosp"
              required
              value={affHospitalId}
              onChange={(e) => setAffHospitalId(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm"
            >
              <option value="">Select hospital...</option>
              {hospitals
                .filter((h) => !detail?.affiliations.some((a) => a.hospital_id === h.hospital_id))
                .map((h) => (
                  <option key={h.hospital_id} value={h.hospital_id}>
                    {h.hospital_name} ({h.hospital_code})
                  </option>
                ))}
            </select>
          </div>
          <div>
            <label htmlFor="aff_status" className="block text-xs font-semibold text-slate-700">
              Affiliation Status
            </label>
            <select
              id="aff_status"
              value={affStatus}
              onChange={(e) => setAffStatus(e.target.value as DoctorStatus)}
              className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm"
            >
              <option value="Active">Active</option>
              <option value="Pending">Pending</option>
              <option value="Inactive">Inactive</option>
            </select>
          </div>
          <label className="inline-flex items-center gap-2 text-xs font-medium text-slate-700">
            <input
              type="checkbox"
              checked={affOnline}
              onChange={(e) => setAffOnline(e.target.checked)}
              className="h-4 w-4 rounded border-slate-300 text-indigo-700"
            />
            Enable online consultations at this hospital
          </label>
          <div className="flex justify-end gap-2 border-t border-slate-100 pt-4">
            <button
              type="button"
              onClick={() => setAffModalOpen(false)}
              className="rounded-md border border-slate-300 px-4 py-2 text-xs font-semibold text-slate-700"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={addAffMutation.isPending}
              className="rounded-md bg-indigo-700 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-800 disabled:opacity-50"
            >
              {addAffMutation.isPending ? "Linking..." : "Add Affiliation"}
            </button>
          </div>
        </form>
      </FormModal>

      {/* ASSIGN DEPARTMENTS (SCOPED TO HOSPITAL) MODAL */}
      <FormModal
        open={deptAssignHospitalId !== null && detail !== undefined}
        title="Assign Hospital Departments"
        description="Departments are strictly isolated to the selected affiliated hospital."
        errorMessage={
          saveDeptsMutation.isError
            ? extractPlatformError(saveDeptsMutation.error, "Unable to update departments.")
            : null
        }
        onClose={() => setDeptAssignHospitalId(null)}
      >
        <div className="space-y-4">
          {lookupDepartments.filter((d) => d.hospital_id === deptAssignHospitalId).length === 0 ? (
            <p className="text-xs text-slate-500">
              No departments exist in this hospital yet. Create departments first.
            </p>
          ) : (
            <div className="space-y-2">
              {lookupDepartments
                .filter((d) => d.hospital_id === deptAssignHospitalId)
                .map((d) => {
                  const checked = deptAssignIds.includes(d.department_id);
                  return (
                    <label
                      key={d.department_id}
                      className="flex items-center justify-between rounded-md border border-slate-200 px-3 py-2 text-xs hover:bg-slate-50"
                    >
                      <span className="flex items-center gap-2 font-medium text-slate-800">
                        <input
                          type="checkbox"
                          checked={checked}
                          onChange={() =>
                            setDeptAssignIds((prev) =>
                              checked
                                ? prev.filter((id) => id !== d.department_id)
                                : [...prev, d.department_id],
                            )
                          }
                        />
                        {d.department_name}
                      </span>
                      <SemanticBadge>{d.is_active ? "Active" : "Inactive"}</SemanticBadge>
                    </label>
                  );
                })}
            </div>
          )}
          <div className="flex justify-end gap-2 border-t border-slate-100 pt-4">
            <button
              type="button"
              onClick={() => setDeptAssignHospitalId(null)}
              className="rounded-md border border-slate-300 px-4 py-2 text-xs font-semibold text-slate-700"
            >
              Cancel
            </button>
            <button
              type="button"
              disabled={saveDeptsMutation.isPending}
              onClick={() => {
                if (!detail || !deptAssignHospitalId) return;
                saveDeptsMutation.mutate({
                  doctorId: detail.doctor_id,
                  hospitalId: deptAssignHospitalId,
                  departmentIds: deptAssignIds,
                });
              }}
              className="rounded-md bg-indigo-700 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-800 disabled:opacity-50"
            >
              {saveDeptsMutation.isPending ? "Saving..." : "Save Assignments"}
            </button>
          </div>
        </div>
      </FormModal>

      {/* ASSIGN SPECIALIZATIONS MODAL */}
      <FormModal
        open={specAssignOpen && detail !== undefined}
        title="Assign Clinical Specializations"
        description="Select canonical specializations held by this doctor across their clinical profile."
        errorMessage={
          saveSpecsMutation.isError
            ? extractPlatformError(saveSpecsMutation.error, "Unable to update specializations.")
            : null
        }
        onClose={() => setSpecAssignOpen(false)}
      >
        <div className="space-y-4">
          {lookupSpecializations.length === 0 ? (
            <p className="text-xs text-slate-500">
              No canonical specializations exist yet. Add them in the Specializations tab.
            </p>
          ) : (
            <div className="max-h-64 space-y-1.5 overflow-y-auto">
              {lookupSpecializations.map((s) => {
                const checked = specAssignIds.includes(s.specialization_id);
                return (
                  <label
                    key={s.specialization_id}
                    className="flex items-center justify-between rounded-md border border-slate-200 px-3 py-2 text-xs hover:bg-slate-50"
                  >
                    <span className="flex items-center gap-2 font-medium text-slate-800">
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={() =>
                          setSpecAssignIds((prev) =>
                            checked
                              ? prev.filter((id) => id !== s.specialization_id)
                              : [...prev, s.specialization_id],
                          )
                        }
                      />
                      {s.specialization_name}
                    </span>
                    <SemanticBadge>{s.is_active ? "Active" : "Inactive"}</SemanticBadge>
                  </label>
                );
              })}
            </div>
          )}
          <div className="flex justify-end gap-2 border-t border-slate-100 pt-4">
            <button
              type="button"
              onClick={() => setSpecAssignOpen(false)}
              className="rounded-md border border-slate-300 px-4 py-2 text-xs font-semibold text-slate-700"
            >
              Cancel
            </button>
            <button
              type="button"
              disabled={saveSpecsMutation.isPending}
              onClick={() => {
                if (!detail) return;
                saveSpecsMutation.mutate({
                  doctorId: detail.doctor_id,
                  specializationIds: specAssignIds,
                });
              }}
              className="rounded-md bg-indigo-700 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-800 disabled:opacity-50"
            >
              {saveSpecsMutation.isPending ? "Saving..." : "Save Specializations"}
            </button>
          </div>
        </div>
      </FormModal>

      {/* LIFECYCLE CONFIRM DIALOG */}
      <ConfirmDialog
        open={lifecycleConfirm !== null}
        title={
          lifecycleConfirm?.mode === "block_login"
            ? `Block Login for ${lifecycleConfirm.doctor.display_name}`
            : lifecycleConfirm?.mode === "suspend"
              ? `Suspend ${lifecycleConfirm.doctor.display_name}`
              : lifecycleConfirm?.mode === "restore"
                ? `Restore ${lifecycleConfirm.doctor.display_name}`
                : lifecycleConfirm?.mode === "deactivate"
                  ? `Deactivate ${lifecycleConfirm.doctor.display_name}`
                  : `Activate ${lifecycleConfirm?.doctor.display_name ?? ""}`
        }
        description={
          lifecycleConfirm
            ? `Confirm ${lifecycleConfirm.mode.replace("_", " ")} action for ${lifecycleConfirm.doctor.display_name}?`
            : ""
        }
        consequence={
          lifecycleConfirm?.mode === "block_login"
            ? "Disables the underlying Entra UserAccount immediately and deactivates all active hospital memberships."
            : lifecycleConfirm?.mode === "suspend"
              ? "Marks the doctor Inactive across all hospital affiliations and deactivates Doctor hospital memberships."
              : lifecycleConfirm?.mode === "restore"
                ? "Restores Active status on both the verified Entra account and global doctor profile."
                : "Updates clinical scheduling availability while preserving all historical clinical records."
        }
        tone={
          lifecycleConfirm?.mode === "block_login"
            ? "danger"
            : lifecycleConfirm?.mode === "suspend" || lifecycleConfirm?.mode === "deactivate"
              ? "warning"
              : "primary"
        }
        reasonLabel={
          lifecycleConfirm &&
          (lifecycleConfirm.mode === "suspend" || lifecycleConfirm.mode === "block_login")
            ? "Audit Reason (optional)"
            : undefined
        }
        pending={lifecycleMutation.isPending}
        onCancel={() => setLifecycleConfirm(null)}
        onConfirm={(reason) => {
          if (!lifecycleConfirm) return;
          lifecycleMutation.mutate({
            doctorId: lifecycleConfirm.doctor.doctor_id,
            mode: lifecycleConfirm.mode,
            reason,
          });
        }}
      />

      {/* REMOVE AFFILIATION CONFIRM DIALOG */}
      <ConfirmDialog
        open={removeAffConfirm !== null}
        title="Remove Hospital Affiliation"
        description={
          removeAffConfirm
            ? `Remove affiliation with ${removeAffConfirm.affiliation.hospital_name}?`
            : ""
        }
        consequence="Removes HospitalDoctor affiliation and clears hospital department links. Blocked automatically if appointments or schedule slots exist at this hospital."
        tone="danger"
        confirmLabel="Remove Affiliation"
        pending={removeAffMutation.isPending}
        errorMessage={
          removeAffMutation.isError
            ? extractPlatformError(removeAffMutation.error, "Unable to remove affiliation.")
            : null
        }
        onCancel={() => {
          removeAffMutation.reset();
          setRemoveAffConfirm(null);
        }}
        onConfirm={() => {
          if (!removeAffConfirm) return;
          removeAffMutation.mutate({
            doctorId: removeAffConfirm.doctorId,
            hospitalId: removeAffConfirm.affiliation.hospital_id,
          });
        }}
      />
    </div>
  );
}
