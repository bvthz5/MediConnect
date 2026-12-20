import type {
  AuditLogItem,
  HospitalStatus,
  PlatformHospitalAdminMembershipItem,
} from "@mediconnect/shared-types";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { AdminIcon } from "../../components/AdminIcon";
import {
  CardGridSkeleton,
  ConfirmDialog,
  DetailDrawer,
  EmptyState,
  ErrorState,
  formatDateTime,
  formatNumber,
  FormModal,
  KpiCard,
  SegmentedTabs,
  SemanticBadge,
  TableSkeleton,
} from "./components/PlatformPrimitives";
import { useToast } from "./components/ToastProvider";
import {
  deletePlatformHospital,
  extractPlatformError,
  fetchPlatformHospitalDetail,
  invitePlatformHospitalAdmin,
  linkPlatformHospitalAdminIdentity,
  platformKeys,
  reactivatePlatformHospital,
  resendPlatformHospitalAdminInvitation,
  revokePlatformHospitalAdmin,
  setPlatformHospitalActive,
  setPlatformHospitalAdminActive,
  suspendPlatformHospital,
  updatePlatformHospital,
} from "./platformApi";

type DetailTab =
  | "overview"
  | "departments"
  | "doctors"
  | "administrators"
  | "specializations"
  | "configuration"
  | "activity";

type LifecycleAction = "activate" | "reactivate" | "deactivate" | "suspend";

export function PlatformHospitalDetailPage() {
  const { hospitalId } = useParams<{ hospitalId: string }>();
  const numericId = Number(hospitalId);
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { pushToast } = useToast();

  const [tab, setTab] = useState<DetailTab>("overview");
  const [editOpen, setEditOpen] = useState(false);
  const [editName, setEditName] = useState("");
  const [editRegNo, setEditRegNo] = useState("");
  const [editStatus, setEditStatus] = useState<HospitalStatus>("Active");
  const [confirmAction, setConfirmAction] = useState<LifecycleAction | null>(null);
  const [confirmDelete, setConfirmDelete] = useState(false);

  // Admin invite & identity linking inside hospital context
  const [inviteOpen, setInviteOpen] = useState(false);
  const [inviteName, setInviteName] = useState("");
  const [inviteEmail, setInviteEmail] = useState("");
  const [linkingAdmin, setLinkingAdmin] = useState<PlatformHospitalAdminMembershipItem | null>(
    null,
  );
  const [linkOid, setLinkOid] = useState("");
  const [inspectEvent, setInspectEvent] = useState<AuditLogItem | null>(null);

  const query = useQuery({
    queryKey: platformKeys.hospitalDetail(numericId),
    queryFn: () => fetchPlatformHospitalDetail(numericId),
    enabled: Number.isInteger(numericId) && numericId > 0,
  });

  const invalidate = async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: platformKeys.hospitalDetail(numericId) }),
      queryClient.invalidateQueries({ queryKey: platformKeys.hospitalsAll }),
      queryClient.invalidateQueries({ queryKey: platformKeys.dashboardAll }),
      queryClient.invalidateQueries({ queryKey: platformKeys.hospitalAdminsAll }),
      queryClient.invalidateQueries({ queryKey: platformKeys.notifications }),
    ]);
  };

  const statusMutation = useMutation({
    mutationFn: (action: LifecycleAction) => {
      if (action === "suspend") return suspendPlatformHospital(numericId);
      if (action === "reactivate") return reactivatePlatformHospital(numericId);
      return setPlatformHospitalActive(numericId, action === "activate");
    },
    onSuccess: async (updated) => {
      await invalidate();
      setConfirmAction(null);
      pushToast({
        tone: "success",
        title: "Hospital status changed",
        description: `${updated.hospital_name} is now ${updated.hospital_status}.`,
      });
    },
    onError: (err) => {
      pushToast({
        tone: "error",
        title: "Status update failed",
        description: extractPlatformError(err, "Unable to update hospital status."),
      });
    },
  });

  const editMutation = useMutation({
    mutationFn: () =>
      updatePlatformHospital(numericId, {
        hospital_name: editName.trim(),
        registration_number: editRegNo.trim(),
        hospital_status: editStatus,
      }),
    onSuccess: async (updated) => {
      await invalidate();
      setEditOpen(false);
      pushToast({
        tone: "success",
        title: "Hospital profile updated",
        description: `Updated ${updated.hospital_name}.`,
      });
    },
  });

  const deleteMutation = useMutation({
    mutationFn: () => deletePlatformHospital(numericId),
    onSuccess: async () => {
      await invalidate();
      pushToast({
        tone: "success",
        title: "Unused hospital deleted",
        description: "The hospital had zero dependent records and was removed.",
      });
      navigate("/platform/hospitals");
    },
  });

  const inviteMutation = useMutation({
    mutationFn: () =>
      invitePlatformHospitalAdmin({
        hospital_id: numericId,
        full_name: inviteName.trim(),
        email: inviteEmail.trim(),
      }),
    onSuccess: async (res) => {
      await invalidate();
      setInviteOpen(false);
      setInviteName("");
      setInviteEmail("");
      pushToast({
        tone: res.email_delivery_status === "delivery_failed" ? "warning" : "success",
        title:
          res.email_delivery_status === "invitation_created"
            ? "HospitalAdmin invitation created"
            : "HospitalAdmin invitation recorded",
        description: `${res.membership.display_name} (${res.invitation_status}). ${res.email_delivery_note}`,
      });
    },
  });

  const linkMutation = useMutation({
    mutationFn: ({ membershipId, oid }: { membershipId: number; oid: string }) =>
      linkPlatformHospitalAdminIdentity(membershipId, { external_subject_id: oid.trim() }),
    onSuccess: async (updated) => {
      await invalidate();
      setLinkingAdmin(null);
      setLinkOid("");
      pushToast({
        tone: "success",
        title: "Entra identity linked",
        description: `${updated.display_name} is now active for ${updated.hospital_name}.`,
      });
    },
  });

  const adminToggleMutation = useMutation({
    mutationFn: async ({
      membershipId,
      mode,
    }: {
      membershipId: number;
      mode: "activate" | "deactivate" | "revoke" | "resend";
    }): Promise<void> => {
      if (mode === "revoke") {
        await revokePlatformHospitalAdmin(membershipId);
      } else if (mode === "resend") {
        await resendPlatformHospitalAdminInvitation(membershipId);
      } else {
        await setPlatformHospitalAdminActive(membershipId, mode === "activate");
      }
    },
    onSuccess: async () => {
      await invalidate();
      pushToast({
        tone: "success",
        title: "Administrator membership updated",
      });
    },
    onError: (err) => {
      pushToast({
        tone: "error",
        title: "Action failed",
        description: extractPlatformError(err, "Unable to update administrator membership."),
      });
    },
  });

  if (query.isLoading) {
    return (
      <div className="space-y-6">
        <CardGridSkeleton count={4} />
        <TableSkeleton rows={5} cols={4} />
      </div>
    );
  }

  if (query.isError || !query.data) {
    return (
      <ErrorState
        title="Unable to load hospital profile"
        description={extractPlatformError(query.error, "Hospital was not found.")}
        onRetry={() => void query.refetch()}
      />
    );
  }

  const h = query.data;
  const doctors = h.doctors ?? [];
  const stats = h.operational_stats;
  const deps = h.dependencies;
  const configItems =
    h.configuration_items && h.configuration_items.length > 0
      ? h.configuration_items
      : Object.entries(h.configuration_summary).map(([config_key, config_value]) => ({
          config_key,
          config_value,
          description: null,
          updated_at: null,
        }));

  const isSuspendedOrInactive =
    h.hospital_status === "Suspended" || h.hospital_status === "Inactive";

  const tabs = [
    { id: "overview" as const, label: "Overview", icon: "dashboard" as const },
    { id: "departments" as const, label: "Departments", count: h.department_count, icon: "layers" as const },
    { id: "doctors" as const, label: "Doctors", count: h.doctor_count, icon: "stethoscope" as const },
    {
      id: "administrators" as const,
      label: "Hospital Administrators",
      count: h.administrators.length,
      icon: "userCheck" as const,
    },
    {
      id: "specializations" as const,
      label: "Specializations",
      count: h.specialization_count,
      icon: "activity" as const,
    },
    {
      id: "configuration" as const,
      label: "Configuration",
      count: configItems.length,
      icon: "sliders" as const,
    },
    { id: "activity" as const, label: "Activity", count: h.audit_history.length, icon: "shieldCheck" as const },
  ];

  return (
    <div className="space-y-6">
      {/* Persistent Hospital Context Banner */}
      <div className="rounded-lg border border-slate-200/90 bg-white p-5 shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
          <div className="min-w-0">
            <Link
              to="/platform/hospitals"
              className="inline-flex items-center gap-1 text-xs font-medium text-slate-500 transition-colors hover:text-indigo-700"
            >
              <AdminIcon name="chevronLeft" className="h-3.5 w-3.5" />
              Back to Hospitals Directory
            </Link>
            <div className="mt-2 flex flex-wrap items-center gap-2.5">
              <h2 className="text-2xl font-semibold tracking-tight text-slate-900">
                {h.hospital_name}
              </h2>
              <SemanticBadge>{h.hospital_status}</SemanticBadge>
            </div>
            <div className="mt-1.5 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-600">
              <span>
                Code: <span className="font-mono font-semibold text-slate-800">{h.hospital_code}</span>
              </span>
              <span>
                Registration: <strong className="font-medium text-slate-800">{h.registration_number}</strong>
              </span>
              <span>
                Hospital ID: <span className="font-mono text-slate-800">#{h.hospital_id}</span>
              </span>
              <span>Updated {formatDateTime(h.updated_at)}</span>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Link
              to={`/platform/clinical?hospitalId=${h.hospital_id}`}
              className="inline-flex items-center gap-1.5 rounded-md border border-teal-200 bg-teal-50/70 px-3 py-1.5 text-xs font-semibold text-teal-800 transition-colors hover:bg-teal-100/70"
            >
              <AdminIcon name="stethoscope" className="h-3.5 w-3.5" />
              Manage Clinical Directory
            </Link>
            <button
              type="button"
              onClick={() => {
                editMutation.reset();
                setEditName(h.hospital_name);
                setEditRegNo(h.registration_number);
                setEditStatus(h.hospital_status);
                setEditOpen(true);
              }}
              className="inline-flex items-center gap-1.5 rounded-md border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 transition-colors hover:bg-slate-50"
            >
              <AdminIcon name="edit" className="h-3.5 w-3.5" />
              Edit Profile
            </button>
            {h.hospital_status !== "Active" && (
              <button
                type="button"
                onClick={() =>
                  setConfirmAction(isSuspendedOrInactive ? "reactivate" : "activate")
                }
                className="rounded-md bg-emerald-700 px-3 py-1.5 text-xs font-semibold text-white transition-colors hover:bg-emerald-800"
              >
                {isSuspendedOrInactive ? "Reactivate" : "Activate"}
              </button>
            )}
            {h.hospital_status === "Active" && (
              <button
                type="button"
                onClick={() => setConfirmAction("deactivate")}
                className="rounded-md border border-amber-300 bg-amber-50 px-3 py-1.5 text-xs font-semibold text-amber-800 transition-colors hover:bg-amber-100"
              >
                Deactivate
              </button>
            )}
            {h.hospital_status !== "Suspended" && (
              <button
                type="button"
                onClick={() => setConfirmAction("suspend")}
                className="rounded-md bg-rose-700 px-3 py-1.5 text-xs font-semibold text-white transition-colors hover:bg-rose-800"
              >
                Suspend
              </button>
            )}
          </div>
        </div>
      </div>

      {/* Compact Hospital Footprint KPIs */}
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <KpiCard
          label="Active HospitalAdmins"
          value={h.active_admin_count}
          subtext={stats ? `${stats.pending_admins} pending identity link` : undefined}
          icon="userCheck"
          tone="indigo"
        />
        <KpiCard
          label="Departments"
          value={h.department_count}
          subtext={stats ? `${stats.active_departments} active · ${stats.inactive_departments} inactive` : undefined}
          icon="layers"
          tone="teal"
        />
        <KpiCard
          label="Affiliated Doctors"
          value={h.doctor_count}
          subtext={stats ? `${stats.active_doctors} active · ${stats.pending_doctors} pending` : undefined}
          icon="stethoscope"
          tone="neutral"
        />
        <KpiCard
          label="Adopted Specializations"
          value={h.specialization_count}
          subtext={stats ? `${stats.active_specializations} active · ${stats.enrolled_patients} patients` : undefined}
          icon="activity"
          tone="neutral"
        />
      </div>

      {/* 7 Detail Tabs */}
      <SegmentedTabs
        tabs={tabs}
        activeTab={tab}
        onChange={setTab}
        ariaLabel="Hospital profile sections"
      />

      <div key={tab} className="mc-tab-enter">
        {/* TAB 1: OVERVIEW */}
        {tab === "overview" && (
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
            <div className="space-y-6 lg:col-span-2">
              <section className="rounded-lg border border-slate-200/90 bg-white p-5 shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
                <h3 className="text-sm font-semibold text-slate-900">Tenant Metadata</h3>
                <dl className="mt-4 grid grid-cols-1 gap-4 text-sm sm:grid-cols-2">
                  <div className="rounded-md bg-slate-50/70 p-3">
                    <dt className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                      Hospital Name
                    </dt>
                    <dd className="mt-1 font-medium text-slate-900">{h.hospital_name}</dd>
                  </div>
                  <div className="rounded-md bg-slate-50/70 p-3">
                    <dt className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                      Hospital Code
                    </dt>
                    <dd className="mt-1 font-mono font-medium text-slate-900">{h.hospital_code}</dd>
                  </div>
                  <div className="rounded-md bg-slate-50/70 p-3">
                    <dt className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                      Registration Number
                    </dt>
                    <dd className="mt-1 font-medium text-slate-900">{h.registration_number}</dd>
                  </div>
                  <div className="rounded-md bg-slate-50/70 p-3">
                    <dt className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                      Lifecycle Status
                    </dt>
                    <dd className="mt-1">
                      <SemanticBadge>{h.hospital_status}</SemanticBadge>
                    </dd>
                  </div>
                  <div className="rounded-md bg-slate-50/70 p-3">
                    <dt className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                      Registered On
                    </dt>
                    <dd className="mt-1 tabular-nums text-slate-800">{formatDateTime(h.created_at)}</dd>
                  </div>
                  <div className="rounded-md bg-slate-50/70 p-3">
                    <dt className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                      Last Updated
                    </dt>
                    <dd className="mt-1 tabular-nums text-slate-800">{formatDateTime(h.updated_at)}</dd>
                  </div>
                </dl>
              </section>

              {stats && (
                <section className="rounded-lg border border-slate-200/90 bg-white p-5 shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
                  <h3 className="text-sm font-semibold text-slate-900">Operational Statistics</h3>
                  <p className="mt-0.5 text-xs text-slate-500">
                    Aggregate hospital counts from live database records (zero patient PHI exposed).
                  </p>
                  <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-3">
                    {[
                      ["Enrolled Patients", stats.enrolled_patients],
                      ["Total Appointments", stats.total_appointments],
                      ["Booked Upcoming", stats.upcoming_appointments],
                      ["Available Slots", stats.available_slots],
                      ["Reserved Slots", stats.reserved_slots],
                      ["Inactive Doctors", stats.inactive_doctors],
                    ].map(([label, val]) => (
                      <div key={String(label)} className="rounded-md border border-slate-100 p-3">
                        <p className="text-[11px] text-slate-500">{label}</p>
                        <p className="mt-1 text-lg font-semibold tabular-nums text-slate-900">
                          {formatNumber(Number(val))}
                        </p>
                      </div>
                    ))}
                  </div>
                </section>
              )}
            </div>

            {/* Dependency Protection & Safe Lifecycle */}
            <section className="rounded-lg border border-slate-200/90 bg-white p-5 shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
              <div className="flex items-center gap-2">
                <AdminIcon name="shieldCheck" className="h-4 w-4 text-teal-700" />
                <h3 className="text-sm font-semibold text-slate-900">
                  Data Integrity &amp; Lifecycle Protection
                </h3>
              </div>
              <p className="mt-2 text-xs leading-relaxed text-slate-600">
                MediConnect prevents unsafe deletion of hospitals that hold clinical, appointment,
                membership, or audit records. Prefer <strong>Suspend</strong> or{" "}
                <strong>Deactivate</strong> for operational lifecycle management.
              </p>

              {deps && (
                <dl className="mt-4 space-y-2 rounded-md border border-slate-100 bg-slate-50/70 p-3 text-xs">
                  <div className="flex justify-between">
                    <dt className="text-slate-600">Departments</dt>
                    <dd className="font-semibold tabular-nums text-slate-900">{deps.departments}</dd>
                  </div>
                  <div className="flex justify-between">
                    <dt className="text-slate-600">Doctor Affiliations</dt>
                    <dd className="font-semibold tabular-nums text-slate-900">{deps.doctors}</dd>
                  </div>
                  <div className="flex justify-between">
                    <dt className="text-slate-600">User Memberships</dt>
                    <dd className="font-semibold tabular-nums text-slate-900">{deps.memberships}</dd>
                  </div>
                  <div className="flex justify-between">
                    <dt className="text-slate-600">Enrolled Patients</dt>
                    <dd className="font-semibold tabular-nums text-slate-900">{deps.patients}</dd>
                  </div>
                  <div className="flex justify-between">
                    <dt className="text-slate-600">Appointments</dt>
                    <dd className="font-semibold tabular-nums text-slate-900">{deps.appointments}</dd>
                  </div>
                  <div className="flex justify-between">
                    <dt className="text-slate-600">Immutable Audit Events</dt>
                    <dd className="font-semibold tabular-nums text-slate-900">{deps.audit_events}</dd>
                  </div>
                </dl>
              )}

              {deps && !deps.can_delete ? (
                <div className="mt-4 rounded-md border border-amber-200 bg-amber-50/70 p-3 text-xs text-amber-900">
                  <p className="font-semibold">Destructive deletion blocked</p>
                  <p className="mt-1 leading-relaxed">{deps.reason}</p>
                </div>
              ) : (
                <div className="mt-4">
                  <button
                    type="button"
                    onClick={() => setConfirmDelete(true)}
                    className="inline-flex w-full items-center justify-center gap-1.5 rounded-md border border-rose-300 bg-white px-3 py-2 text-xs font-semibold text-rose-700 hover:bg-rose-50"
                  >
                    <AdminIcon name="trash" className="h-3.5 w-3.5" />
                    Delete Unused Hospital
                  </button>
                </div>
              )}
            </section>
          </div>
        )}

        {/* TAB 2: DEPARTMENTS */}
        {tab === "departments" && (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <p className="text-xs text-slate-600">
                Clinical departments belonging exclusively to <strong>{h.hospital_name}</strong>.
              </p>
              <Link
                to={`/platform/clinical?hospitalId=${h.hospital_id}&tab=departments`}
                className="inline-flex items-center gap-1.5 rounded-md bg-indigo-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-indigo-800"
              >
                Manage Departments in Clinical Directory →
              </Link>
            </div>
            {h.departments.length === 0 ? (
              <EmptyState
                icon="layers"
                title="No departments configured"
                description={`Create departments for ${h.hospital_name} in the Clinical Directory module.`}
              />
            ) : (
              <div className="overflow-hidden rounded-lg border border-slate-200/90 bg-white">
                <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
                  <thead className="bg-slate-50 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                    <tr>
                      <th className="px-4 py-3">Department</th>
                      <th className="px-4 py-3">Description</th>
                      <th className="px-4 py-3">Assigned Doctors</th>
                      <th className="px-4 py-3">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {h.departments.map((d) => (
                      <tr key={d.department_id} className="hover:bg-slate-50/70">
                        <td className="px-4 py-3 font-medium text-slate-900">{d.department_name}</td>
                        <td className="px-4 py-3 text-xs text-slate-600">{d.description || "—"}</td>
                        <td className="px-4 py-3 text-xs tabular-nums text-slate-700">
                          {formatNumber(d.doctor_count ?? 0)}
                        </td>
                        <td className="px-4 py-3">
                          <SemanticBadge>{d.is_active ? "Active" : "Inactive"}</SemanticBadge>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}

        {/* TAB 3: DOCTORS */}
        {tab === "doctors" && (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <p className="text-xs text-slate-600">
                Doctors affiliated with <strong>{h.hospital_name}</strong> via HospitalDoctor records.
              </p>
              <Link
                to={`/platform/clinical?hospitalId=${h.hospital_id}&tab=doctors`}
                className="inline-flex items-center gap-1.5 rounded-md bg-indigo-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-indigo-800"
              >
                Manage Doctors in Clinical Directory →
              </Link>
            </div>
            {doctors.length === 0 ? (
              <EmptyState
                icon="stethoscope"
                title="No affiliated doctors"
                description={`Onboard or affiliate doctors with ${h.hospital_name} in the Clinical Directory module.`}
              />
            ) : (
              <div className="overflow-hidden rounded-lg border border-slate-200/90 bg-white">
                <div className="overflow-x-auto">
                  <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
                    <thead className="bg-slate-50 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                      <tr>
                        <th className="px-4 py-3">Doctor</th>
                        <th className="px-4 py-3">Registration #</th>
                        <th className="px-4 py-3">Departments</th>
                        <th className="px-4 py-3">Specializations</th>
                        <th className="px-4 py-3">Affiliation Status</th>
                        <th className="px-4 py-3">Account</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {doctors.map((doc) => (
                        <tr key={doc.doctor_id} className="hover:bg-slate-50/70">
                          <td className="px-4 py-3">
                            <p className="font-medium text-slate-900">
                              Dr. {doc.first_name} {doc.last_name}
                            </p>
                            <p className="text-xs text-slate-500">{doc.email}</p>
                          </td>
                          <td className="px-4 py-3 font-mono text-xs text-slate-700">
                            {doc.professional_registration_no}
                          </td>
                          <td className="px-4 py-3 text-xs text-slate-700">
                            {doc.departments.length > 0 ? doc.departments.join(", ") : "Unassigned"}
                          </td>
                          <td className="px-4 py-3 text-xs text-slate-700">
                            {doc.specializations.length > 0 ? doc.specializations.join(", ") : "—"}
                          </td>
                          <td className="px-4 py-3">
                            <SemanticBadge>{doc.doctor_status}</SemanticBadge>
                          </td>
                          <td className="px-4 py-3">
                            <SemanticBadge>{doc.account_status}</SemanticBadge>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </div>
        )}

        {/* TAB 4: HOSPITAL ADMINISTRATORS */}
        {tab === "administrators" && (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <p className="text-xs text-slate-600">
                Workforce Entra ID HospitalAdmins authorized for <strong>{h.hospital_name}</strong>.
              </p>
              <button
                type="button"
                onClick={() => {
                  inviteMutation.reset();
                  setInviteOpen(true);
                }}
                className="inline-flex items-center gap-1.5 rounded-md bg-indigo-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-indigo-800"
              >
                <AdminIcon name="plus" className="h-3.5 w-3.5" />
                Invite HospitalAdmin
              </button>
            </div>
            {h.administrators.length === 0 ? (
              <EmptyState
                icon="userCheck"
                title="No HospitalAdmins assigned"
                description={`Invite a Microsoft Entra ID administrator to manage ${h.hospital_name}.`}
              />
            ) : (
              <div className="overflow-hidden rounded-lg border border-slate-200/90 bg-white">
                <div className="overflow-x-auto">
                  <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
                    <thead className="bg-slate-50 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                      <tr>
                        <th className="px-4 py-3">Administrator</th>
                        <th className="px-4 py-3">Identity Linkage</th>
                        <th className="px-4 py-3">Onboarding Status</th>
                        <th className="px-4 py-3">Membership</th>
                        <th className="px-4 py-3 text-right">Actions</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {h.administrators.map((a) => (
                        <tr key={a.membership_id} className="hover:bg-slate-50/70">
                          <td className="px-4 py-3">
                            <p className="font-medium text-slate-900">{a.display_name}</p>
                            <p className="text-xs text-slate-500">{a.email}</p>
                          </td>
                          <td className="px-4 py-3">
                            <SemanticBadge tone={a.identity_linked ? "success" : "warning"}>
                              {a.identity_linked ? "Entra OID Linked" : "Pending Link"}
                            </SemanticBadge>
                          </td>
                          <td className="px-4 py-3">
                            <SemanticBadge>
                              {a.invitation_status === "PendingInvitation"
                                ? "Pending Invitation"
                                : a.invitation_status}
                            </SemanticBadge>
                          </td>
                          <td className="px-4 py-3 text-xs text-slate-700">
                            {a.is_active ? "Active" : "Inactive"}
                          </td>
                          <td className="px-4 py-3 text-right">
                            <div className="inline-flex gap-1.5">
                              {!a.identity_linked && (
                                <>
                                  <button
                                    type="button"
                                    onClick={() => {
                                      linkMutation.reset();
                                      setLinkOid("");
                                      setLinkingAdmin(a);
                                    }}
                                    className="rounded px-2 py-1 text-xs font-semibold text-indigo-700 hover:bg-indigo-50"
                                  >
                                    Link Entra ID
                                  </button>
                                  <button
                                    type="button"
                                    onClick={() =>
                                      adminToggleMutation.mutate({
                                        membershipId: a.membership_id,
                                        mode: "resend",
                                      })
                                    }
                                    className="rounded px-2 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
                                  >
                                    Resend
                                  </button>
                                </>
                              )}
                              {a.identity_linked && (
                                <button
                                  type="button"
                                  onClick={() =>
                                    adminToggleMutation.mutate({
                                      membershipId: a.membership_id,
                                      mode: a.is_active ? "deactivate" : "activate",
                                    })
                                  }
                                  className="rounded px-2 py-1 text-xs font-medium text-amber-700 hover:bg-amber-50"
                                >
                                  {a.is_active ? "Suspend" : "Activate"}
                                </button>
                              )}
                              {a.is_active && (
                                <button
                                  type="button"
                                  onClick={() =>
                                    adminToggleMutation.mutate({
                                      membershipId: a.membership_id,
                                      mode: "revoke",
                                    })
                                  }
                                  className="rounded px-2 py-1 text-xs font-medium text-rose-700 hover:bg-rose-50"
                                >
                                  Revoke
                                </button>
                              )}
                            </div>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </div>
        )}

        {/* TAB 5: SPECIALIZATIONS */}
        {tab === "specializations" && (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <p className="text-xs text-slate-600">
                Canonical specializations adopted by <strong>{h.hospital_name}</strong>.
              </p>
              <Link
                to={`/platform/clinical?hospitalId=${h.hospital_id}&tab=specializations`}
                className="inline-flex items-center gap-1.5 rounded-md bg-indigo-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-indigo-800"
              >
                Manage Hospital Adoption in Clinical Directory →
              </Link>
            </div>
            {h.specializations.length === 0 ? (
              <EmptyState
                icon="activity"
                title="No specializations adopted"
                description={`Adopt canonical clinical specializations for ${h.hospital_name} in Clinical Directory.`}
              />
            ) : (
              <div className="overflow-hidden rounded-lg border border-slate-200/90 bg-white">
                <div className="divide-y divide-slate-100">
                  {h.specializations.map((s) => (
                    <div
                      key={s.specialization_id}
                      className="flex items-center justify-between px-4 py-3 text-sm"
                    >
                      <div>
                        <p className="font-medium text-slate-900">{s.specialization_name}</p>
                        {s.global_is_active === false && (
                          <p className="text-[11px] text-amber-700">
                            Disabled in global canonical catalog
                          </p>
                        )}
                      </div>
                      <SemanticBadge>{s.is_active ? "Active" : "Inactive"}</SemanticBadge>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}

        {/* TAB 6: CONFIGURATION */}
        {tab === "configuration" && (
          <div className="overflow-hidden rounded-lg border border-slate-200/90 bg-white shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
            <div className="border-b border-slate-200 bg-slate-50/70 px-4 py-3">
              <h3 className="text-sm font-semibold text-slate-900">Hospital Configuration Summary</h3>
              <p className="text-xs text-slate-500">
                Read-only operational settings managed by the hospital&apos;s HospitalAdmin workspace.
              </p>
            </div>
            {configItems.length === 0 ? (
              <div className="p-6">
                <EmptyState
                  icon="sliders"
                  title="No hospital configuration recorded"
                  description="This hospital has not saved custom profile, contact, or scheduling configuration keys yet."
                />
              </div>
            ) : (
              <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
                <thead className="bg-slate-50 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                  <tr>
                    <th className="px-4 py-2.5">Config Key</th>
                    <th className="px-4 py-2.5">Value</th>
                    <th className="px-4 py-2.5">Updated</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {configItems.map((c) => (
                    <tr key={c.config_key}>
                      <td className="px-4 py-3 font-mono text-xs text-slate-700">{c.config_key}</td>
                      <td className="px-4 py-3 font-medium text-slate-900">{c.config_value}</td>
                      <td className="px-4 py-3 text-xs tabular-nums text-slate-500">
                        {formatDateTime(c.updated_at)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        )}

        {/* TAB 7: ACTIVITY */}
        {tab === "activity" && (
          <div className="overflow-hidden rounded-lg border border-slate-200/90 bg-white shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
            <div className="flex items-center justify-between border-b border-slate-200 bg-slate-50/70 px-4 py-3">
              <div>
                <h3 className="text-sm font-semibold text-slate-900">Hospital Audit History</h3>
                <p className="text-xs text-slate-500">
                  Append-only administrative and security events scoped to {h.hospital_name}.
                </p>
              </div>
              <Link
                to={`/platform/audit-logs?hospital_id=${h.hospital_id}`}
                className="text-xs font-semibold text-indigo-700 hover:underline"
              >
                Open in Audit Console →
              </Link>
            </div>
            {h.audit_history.length === 0 ? (
              <div className="p-6">
                <EmptyState
                  icon="shieldCheck"
                  title="No hospital audit events"
                  description="Lifecycle, department, doctor, and admin membership events for this hospital appear here."
                />
              </div>
            ) : (
              <div className="divide-y divide-slate-100">
                {h.audit_history.map((ev) => (
                  <button
                    key={ev.audit_event_id}
                    type="button"
                    onClick={() => setInspectEvent(ev)}
                    className="flex w-full items-start justify-between gap-4 px-4 py-3 text-left transition-colors hover:bg-slate-50"
                  >
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <SemanticBadge
                          tone={
                            ev.outcome === "Denied" || ev.outcome === "Failure" ? "danger" : "info"
                          }
                        >
                          {ev.event_type}
                        </SemanticBadge>
                        <span className="text-xs text-slate-500">
                          {ev.entity_name} {ev.entity_id ? `#${ev.entity_id}` : ""}
                        </span>
                      </div>
                      <p className="mt-1 text-xs text-slate-700">{ev.event_summary}</p>
                      <p className="mt-0.5 text-[11px] text-slate-400">
                        Actor: {ev.actor_display_name ?? (ev.actor_user_id ? `#${ev.actor_user_id}` : "System")}
                      </p>
                    </div>
                    <span className="shrink-0 text-xs tabular-nums text-slate-400">
                      {formatDateTime(ev.occurred_at)}
                    </span>
                  </button>
                ))}
              </div>
            )}
          </div>
        )}
      </div>

      {/* Edit Hospital Modal */}
      <FormModal
        open={editOpen}
        title="Edit Hospital Profile"
        description={`Updating ${h.hospital_code}.`}
        errorMessage={
          editMutation.isError
            ? extractPlatformError(editMutation.error, "Unable to update hospital.")
            : null
        }
        onClose={() => setEditOpen(false)}
      >
        <form
          onSubmit={(e) => {
            e.preventDefault();
            editMutation.mutate();
          }}
          className="space-y-4"
        >
          <div>
            <label htmlFor="detail_hosp_name" className="block text-xs font-semibold text-slate-700">
              Hospital Name
            </label>
            <input
              id="detail_hosp_name"
              required
              minLength={2}
              value={editName}
              onChange={(e) => setEditName(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label htmlFor="detail_hosp_reg" className="block text-xs font-semibold text-slate-700">
              Registration Number
            </label>
            <input
              id="detail_hosp_reg"
              required
              minLength={2}
              value={editRegNo}
              onChange={(e) => setEditRegNo(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label
              htmlFor="detail_hosp_status"
              className="block text-xs font-semibold text-slate-700"
            >
              Status
            </label>
            <select
              id="detail_hosp_status"
              value={editStatus}
              onChange={(e) => setEditStatus(e.target.value as HospitalStatus)}
              className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm"
            >
              <option value="Active">Active</option>
              <option value="Pending">Pending</option>
              <option value="Suspended">Suspended</option>
              <option value="Inactive">Inactive</option>
            </select>
          </div>
          <div className="flex justify-end gap-2 border-t border-slate-100 pt-4">
            <button
              type="button"
              onClick={() => setEditOpen(false)}
              className="rounded-md border border-slate-300 px-4 py-2 text-xs font-semibold text-slate-700"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={editMutation.isPending}
              className="rounded-md bg-indigo-700 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-800 disabled:opacity-50"
            >
              {editMutation.isPending ? "Saving..." : "Save Changes"}
            </button>
          </div>
        </form>
      </FormModal>

      {/* Invite HospitalAdmin Modal */}
      <FormModal
        open={inviteOpen}
        title={`Invite HospitalAdmin for ${h.hospital_name}`}
        description="Creates a HospitalAdmin membership bound to a workforce Microsoft Entra ID identity."
        errorMessage={
          inviteMutation.isError
            ? extractPlatformError(inviteMutation.error, "Unable to invite administrator.")
            : null
        }
        onClose={() => setInviteOpen(false)}
      >
        <form
          onSubmit={(e) => {
            e.preventDefault();
            inviteMutation.mutate();
          }}
          className="space-y-4"
        >
          <div>
            <label htmlFor="hosp_inv_name" className="block text-xs font-semibold text-slate-700">
              Full Name
            </label>
            <input
              id="hosp_inv_name"
              required
              minLength={2}
              value={inviteName}
              onChange={(e) => setInviteName(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label htmlFor="hosp_inv_email" className="block text-xs font-semibold text-slate-700">
              Email Address <span className="text-rose-600">*</span>
            </label>
            <input
              id="hosp_inv_email"
              type="email"
              required
              placeholder="name@hospital.org or personal@outlook.com"
              value={inviteEmail}
              onChange={(e) => setInviteEmail(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
            />
            <p className="mt-1 text-[11px] text-slate-500">
              Personal and official email addresses are supported according to Microsoft Entra tenant policy.
            </p>
          </div>
          <div className="rounded-md border border-slate-200 bg-slate-50/80 p-3 text-xs text-slate-700">
            <div className="flex items-center justify-between gap-2">
              <span className="font-semibold text-slate-800">Assigned Role (Fixed)</span>
              <SemanticBadge tone="indigo">HospitalAdmin</SemanticBadge>
            </div>
            <p className="mt-1.5 text-[11px] leading-relaxed text-slate-600">
              Authentication is handled by Microsoft Entra ID. MediConnect never generates or emails
              passwords, and hospital access activates only after Entra identity verification.
            </p>
          </div>
          <div className="flex justify-end gap-2 border-t border-slate-100 pt-4">
            <button
              type="button"
              onClick={() => setInviteOpen(false)}
              className="rounded-md border border-slate-300 px-4 py-2 text-xs font-semibold text-slate-700"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={inviteMutation.isPending}
              className="rounded-md bg-indigo-700 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-800 disabled:opacity-50"
            >
              {inviteMutation.isPending ? "Inviting..." : "Send Invitation"}
            </button>
          </div>
        </form>
      </FormModal>

      {/* Link Entra Identity Modal */}
      <FormModal
        open={linkingAdmin !== null}
        title="Link Verified Entra Identity"
        description={
          linkingAdmin
            ? `Bind immutable Entra Object ID for ${linkingAdmin.display_name} (${linkingAdmin.email}).`
            : undefined
        }
        errorMessage={
          linkMutation.isError
            ? extractPlatformError(linkMutation.error, "Unable to link Entra OID.")
            : null
        }
        onClose={() => setLinkingAdmin(null)}
      >
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (!linkingAdmin) return;
            linkMutation.mutate({ membershipId: linkingAdmin.membership_id, oid: linkOid });
          }}
          className="space-y-4"
        >
          <div>
            <label htmlFor="hosp_link_oid" className="block text-xs font-semibold text-slate-700">
              Immutable Entra Object ID (oid)
            </label>
            <input
              id="hosp_link_oid"
              required
              minLength={6}
              value={linkOid}
              onChange={(e) => setLinkOid(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 font-mono text-xs"
            />
          </div>
          <div className="flex justify-end gap-2 border-t border-slate-100 pt-4">
            <button
              type="button"
              onClick={() => setLinkingAdmin(null)}
              className="rounded-md border border-slate-300 px-4 py-2 text-xs font-semibold text-slate-700"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={linkMutation.isPending}
              className="rounded-md bg-indigo-700 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-800 disabled:opacity-50"
            >
              {linkMutation.isPending ? "Linking..." : "Link & Activate"}
            </button>
          </div>
        </form>
      </FormModal>

      {/* Lifecycle Confirmation Dialog */}
      <ConfirmDialog
        open={confirmAction !== null}
        title={
          confirmAction === "suspend"
            ? `Suspend ${h.hospital_name}`
            : confirmAction === "deactivate"
              ? `Deactivate ${h.hospital_name}`
              : confirmAction === "reactivate"
                ? `Reactivate ${h.hospital_name}`
                : `Activate ${h.hospital_name}`
        }
        description={`Confirm changing ${h.hospital_name} (${h.hospital_code}) status?`}
        consequence={
          confirmAction === "suspend"
            ? "Suspends hospital operations and blocks tenant-scoped HospitalAdmin requests until reactivated."
            : confirmAction === "deactivate"
              ? "Marks the hospital Inactive while preserving all clinical and audit history."
              : "Restores Active operational status for authorized hospital staff."
        }
        tone={
          confirmAction === "suspend"
            ? "danger"
            : confirmAction === "deactivate"
              ? "warning"
              : "primary"
        }
        confirmLabel={
          confirmAction === "suspend"
            ? "Suspend Hospital"
            : confirmAction === "deactivate"
              ? "Deactivate Hospital"
              : confirmAction === "reactivate"
                ? "Reactivate Hospital"
                : "Activate Hospital"
        }
        pending={statusMutation.isPending}
        onCancel={() => setConfirmAction(null)}
        onConfirm={() => confirmAction && statusMutation.mutate(confirmAction)}
      />

      {/* Safe Delete Confirmation (only when dependencies.can_delete is true) */}
      <ConfirmDialog
        open={confirmDelete}
        title={`Delete ${h.hospital_name}`}
        description="Permanently delete this unused hospital record?"
        consequence="Deletion is permitted only because zero departments, doctors, memberships, patients, appointments, or audit records reference this hospital."
        confirmLabel="Delete Hospital"
        tone="danger"
        pending={deleteMutation.isPending}
        errorMessage={
          deleteMutation.isError
            ? extractPlatformError(deleteMutation.error, "Unable to delete hospital.")
            : null
        }
        onCancel={() => {
          deleteMutation.reset();
          setConfirmDelete(false);
        }}
        onConfirm={() => deleteMutation.mutate()}
      />

      {/* Audit Event Inspector Drawer */}
      <DetailDrawer
        open={inspectEvent !== null}
        title={inspectEvent ? `Audit Event #${inspectEvent.audit_event_id}` : ""}
        subtitle={inspectEvent?.event_type}
        badge={
          inspectEvent ? (
            <SemanticBadge>{inspectEvent.outcome ?? "Success"}</SemanticBadge>
          ) : undefined
        }
        onClose={() => setInspectEvent(null)}
      >
        {inspectEvent && (
          <div className="space-y-4 text-xs">
            <dl className="grid grid-cols-2 gap-3 rounded-lg border border-slate-200 bg-slate-50/70 p-4">
              <div>
                <dt className="text-slate-500">Occurred At</dt>
                <dd className="mt-0.5 font-medium text-slate-900">
                  {formatDateTime(inspectEvent.occurred_at)}
                </dd>
              </div>
              <div>
                <dt className="text-slate-500">Entity</dt>
                <dd className="mt-0.5 font-medium text-slate-900">
                  {inspectEvent.entity_name} {inspectEvent.entity_id ? `#${inspectEvent.entity_id}` : ""}
                </dd>
              </div>
              <div>
                <dt className="text-slate-500">Actor</dt>
                <dd className="mt-0.5 font-medium text-slate-900">
                  {inspectEvent.actor_display_name ?? (inspectEvent.actor_user_id ? `User #${inspectEvent.actor_user_id}` : "System")}
                </dd>
              </div>
              <div>
                <dt className="text-slate-500">Correlation ID</dt>
                <dd className="mt-0.5 break-all font-mono text-[11px] text-slate-700">
                  {inspectEvent.correlation_id ?? "—"}
                </dd>
              </div>
            </dl>
            <div className="rounded-lg border border-slate-200 bg-white p-4">
              <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                Event Summary
              </p>
              <p className="mt-1.5 text-sm leading-relaxed text-slate-800">
                {inspectEvent.event_summary}
              </p>
            </div>
          </div>
        )}
      </DetailDrawer>
    </div>
  );
}
