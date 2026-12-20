import type { RoleName } from "@mediconnect/shared-types";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { AdminIcon } from "../../components/AdminIcon";
import {
  CardGridSkeleton,
  ConfirmDialog,
  EmptyState,
  ErrorState,
  FilterBar,
  formatDateTime,
  formatNumber,
  KpiCard,
  PageHeader,
  SegmentedTabs,
  SemanticBadge,
  TableSkeleton,
} from "./components/PlatformPrimitives";
import { useToast } from "./components/ToastProvider";
import {
  assignPlatformUserRole,
  extractPlatformError,
  fetchPlatformRoles,
  platformKeys,
  revokePlatformUserRole,
} from "./platformApi";

type RolesTab = "catalog" | "matrix" | "assignments" | "audit";
type ScopeFilter = "all" | "Platform" | "Hospital" | "Self-Service";
type EventFilter = "all" | "provisioning" | "authz";

const CANONICAL_ROLES: readonly RoleName[] = [
  "SuperAdmin",
  "HospitalAdmin",
  "Doctor",
  "Patient",
];

const CAPABILITY_MATRIX: ReadonlyArray<{
  domain: string;
  capability: string;
  description: string;
  SuperAdmin: "Allowed" | "Read-Only" | "Denied";
  HospitalAdmin: "Allowed" | "Read-Only" | "Denied";
  Doctor: "Allowed" | "Read-Only" | "Denied";
  Patient: "Allowed" | "Read-Only" | "Denied";
}> = [
  {
    domain: "Platform",
    capability: "Hospital Tenant Lifecycle",
    description: "Create, edit, activate, suspend, deactivate, and inspect hospitals",
    SuperAdmin: "Allowed",
    HospitalAdmin: "Denied",
    Doctor: "Denied",
    Patient: "Denied",
  },
  {
    domain: "Platform",
    capability: "People & Access / Role Governance",
    description: "Manage platform accounts, Entra OID linkage, HospitalAdmin onboarding, and roles",
    SuperAdmin: "Allowed",
    HospitalAdmin: "Denied",
    Doctor: "Denied",
    Patient: "Denied",
  },
  {
    domain: "Clinical Directory",
    capability: "Cross-Hospital Departments, Doctors & Global Specializations",
    description: "Administer hospital-scoped clinical directory and canonical specialization catalogue",
    SuperAdmin: "Allowed",
    HospitalAdmin: "Denied",
    Doctor: "Denied",
    Patient: "Denied",
  },
  {
    domain: "Hospital",
    capability: "Hospital Workspace Configuration & Local Master Data",
    description: "Strictly scoped to assigned active HospitalMembership via X-Hospital-ID",
    SuperAdmin: "Denied",
    HospitalAdmin: "Allowed",
    Doctor: "Denied",
    Patient: "Denied",
  },
  {
    domain: "Governance",
    capability: "Platform Audit & Security Logs (Append-Only)",
    description: "Inspect platform-wide authentication, role, lifecycle, and clinical admin audit trail",
    SuperAdmin: "Read-Only",
    HospitalAdmin: "Denied",
    Doctor: "Denied",
    Patient: "Denied",
  },
  {
    domain: "Governance",
    capability: "Hospital Operational Audit Logs",
    description: "Read-only audit events restricted to assigned hospital tenant",
    SuperAdmin: "Denied",
    HospitalAdmin: "Read-Only",
    Doctor: "Denied",
    Patient: "Denied",
  },
  {
    domain: "Clinical PHI",
    capability: "Consultation Notes, Medical Documents & Prescriptions (SDR-19)",
    description: "Clinical authoring restricted to care-relationship Doctors; Patients read own records",
    SuperAdmin: "Denied",
    HospitalAdmin: "Denied",
    Doctor: "Allowed",
    Patient: "Read-Only",
  },
  {
    domain: "Self-Service",
    capability: "Patient Profile, Privacy Consents & Self-Booking",
    description: "Self-service access strictly scoped to PatientID == authenticated caller",
    SuperAdmin: "Denied",
    HospitalAdmin: "Denied",
    Doctor: "Denied",
    Patient: "Allowed",
  },
];

function MatrixCell({ value }: { value: "Allowed" | "Read-Only" | "Denied" }) {
  if (value === "Allowed") {
    return <SemanticBadge tone="success">Allowed</SemanticBadge>;
  }
  if (value === "Read-Only") {
    return <SemanticBadge tone="indigo">Read-Only</SemanticBadge>;
  }
  return (
    <SemanticBadge tone="neutral" showDot={false}>
      Blocked
    </SemanticBadge>
  );
}

export function PlatformRolesPage() {
  const queryClient = useQueryClient();
  const { pushToast } = useToast();

  const [activeTab, setActiveTab] = useState<RolesTab>("catalog");
  const [scopeFilter, setScopeFilter] = useState<ScopeFilter>("all");
  const [search, setSearch] = useState("");
  const [assignmentSearch, setAssignmentSearch] = useState("");
  const [assignmentRoleFilter, setAssignmentRoleFilter] = useState("");
  const [eventFilter, setEventFilter] = useState<EventFilter>("all");

  const [pendingRoleChange, setPendingRoleChange] = useState<{
    mode: "assign" | "revoke";
    userId: number;
    displayName: string;
    role: RoleName;
  } | null>(null);

  const query = useQuery({
    queryKey: platformKeys.roles,
    queryFn: fetchPlatformRoles,
  });

  const roleMutation = useMutation({
    mutationFn: ({
      mode,
      userId,
      role,
    }: {
      mode: "assign" | "revoke";
      userId: number;
      role: RoleName;
    }) =>
      mode === "assign"
        ? assignPlatformUserRole(userId, { role_name: role })
        : revokePlatformUserRole(userId, role),
    onSuccess: async (updated, vars) => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: platformKeys.roles }),
        queryClient.invalidateQueries({ queryKey: platformKeys.usersAll }),
        queryClient.invalidateQueries({ queryKey: platformKeys.dashboardAll }),
      ]);
      setPendingRoleChange(null);
      pushToast({
        tone: "success",
        title: vars.mode === "assign" ? "Role assigned" : "Role revoked",
        description: `${vars.role} ${vars.mode === "assign" ? "granted to" : "removed from"} ${updated.display_name}.`,
      });
    },
    onError: (err) => {
      pushToast({
        tone: "error",
        title: "Role change blocked",
        description: extractPlatformError(err, "Unable to update role assignment."),
      });
    },
  });

  const data = query.data;
  const normalizedSearch = search.trim().toLowerCase();

  const filteredRoles = useMemo(() => {
    if (!data) return [];
    return data.roles.filter((role) => {
      const roleScope = role.scope ?? "Hospital";
      if (scopeFilter !== "all" && roleScope !== scopeFilter) return false;
      if (!normalizedSearch) return true;
      return (
        role.role_name.toLowerCase().includes(normalizedSearch) ||
        role.description.toLowerCase().includes(normalizedSearch) ||
        role.permissions.some((p) => p.toLowerCase().includes(normalizedSearch)) ||
        (role.portal ?? "").toLowerCase().includes(normalizedSearch)
      );
    });
  }, [data, normalizedSearch, scopeFilter]);

  const filteredAssignments = useMemo(() => {
    const list = data?.role_assignments ?? [];
    const term = assignmentSearch.trim().toLowerCase();
    return list.filter((a) => {
      if (assignmentRoleFilter && !a.roles.includes(assignmentRoleFilter)) return false;
      if (!term) return true;
      return (
        a.display_name.toLowerCase().includes(term) ||
        a.email.toLowerCase().includes(term) ||
        a.roles.some((r) => r.toLowerCase().includes(term)) ||
        a.hospital_scopes.some((s) => s.toLowerCase().includes(term))
      );
    });
  }, [data, assignmentSearch, assignmentRoleFilter]);

  const filteredEvents = useMemo(() => {
    if (!data) return [];
    return data.recent_role_events.filter((ev) => {
      if (eventFilter === "provisioning") {
        return (
          ev.event_type.includes("Role") ||
          ev.event_type.includes("Provision") ||
          ev.event_type.includes("Admin") ||
          ev.event_type.includes("Membership")
        );
      }
      if (eventFilter === "authz") {
        return ev.event_type.startsWith("Auth");
      }
      return true;
    });
  }, [data, eventFilter]);

  if (query.isLoading) {
    return (
      <div className="space-y-6">
        <PageHeader
          eyebrow="Access Control Governance"
          title="Roles & Permissions"
          description="Canonical 4-role RBAC hierarchy, permission matrix, user-to-role relationships, and role audit history."
        />
        <CardGridSkeleton count={4} />
        <TableSkeleton rows={5} cols={4} />
      </div>
    );
  }

  if (query.isError) {
    return (
      <div className="space-y-6">
        <PageHeader
          eyebrow="Access Control Governance"
          title="Roles & Permissions"
          description="Canonical 4-role RBAC hierarchy, permission matrix, user-to-role relationships, and role audit history."
        />
        <ErrorState
          title="Unable to load roles catalog"
          description={extractPlatformError(query.error, "Failed to retrieve RBAC catalog.")}
          onRetry={() => void query.refetch()}
        />
      </div>
    );
  }

  if (!data) return null;

  const totalActiveAssignments = data.roles.reduce((sum, r) => sum + r.user_count, 0);
  const mfaEnforcedRoles = data.roles.filter((r) => r.mfa_required !== false).length;

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Access Control Governance"
        title="Roles & Permissions"
        description="Inspect canonical RBAC roles, verify isolation boundaries, and govern authorized user-to-role assignments with self-escalation protection."
        actions={
          <button
            type="button"
            onClick={() => void query.refetch()}
            className="inline-flex items-center gap-1.5 rounded-md border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            <AdminIcon name="refresh" className="h-3.5 w-3.5" />
            Refresh
          </button>
        }
      />

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard
          label="Canonical System Roles"
          value={data.roles.length}
          subtext="Immutable DB-enforced 4-role model"
          icon="lock"
          tone="indigo"
        />
        <KpiCard
          label="Active Role Assignments"
          value={totalActiveAssignments}
          subtext="Active UserAccounts with verified roles"
          icon="users"
          tone="teal"
        />
        <KpiCard
          label="MFA-Enforced Roles"
          value={`${mfaEnforcedRoles} / ${data.roles.length}`}
          subtext="Server-verified MFA required for workforce"
          icon="shieldCheck"
          tone="success"
        />
        <KpiCard
          label="Role & Auth Audit Events"
          value={data.recent_role_events.length}
          subtext="Recent provisioning & access control trail"
          icon="activity"
          tone="neutral"
        />
      </div>

      <SegmentedTabs
        tabs={[
          { id: "catalog", label: "Canonical Roles", count: data.roles.length, icon: "lock" },
          { id: "matrix", label: "Permission Matrix", icon: "shieldCheck" },
          {
            id: "assignments",
            label: "Role Assignments",
            count: data.role_assignments?.length ?? 0,
            icon: "users",
          },
          {
            id: "audit",
            label: "Role Audit History",
            count: data.recent_role_events.length,
            icon: "activity",
          },
        ]}
        activeTab={activeTab}
        onChange={setActiveTab}
        ariaLabel="Roles and permissions sections"
      />

      <div key={activeTab} className="mc-tab-enter">
        {/* TAB 1: CANONICAL ROLES */}
        {activeTab === "catalog" && (
          <div className="space-y-4">
            <FilterBar
              searchValue={search}
              onSearchChange={setSearch}
              searchLabel="Search roles and permissions"
              searchPlaceholder="Search by role name, workspace, or permission scope (e.g. platform:audit:read)..."
              hasActiveFilters={Boolean(search.trim() || scopeFilter !== "all")}
              onReset={() => {
                setSearch("");
                setScopeFilter("all");
              }}
            >
              <div className="flex flex-wrap gap-1">
                {(["all", "Platform", "Hospital", "Self-Service"] as const).map((scope) => (
                  <button
                    key={scope}
                    type="button"
                    onClick={() => setScopeFilter(scope)}
                    className={`rounded-md px-2.5 py-1.5 text-xs font-semibold transition-colors ${
                      scopeFilter === scope
                        ? "bg-[#0B1528] text-white"
                        : "border border-slate-200 bg-slate-50 text-slate-600 hover:bg-slate-100"
                    }`}
                  >
                    {scope === "all" ? "All Scopes" : scope}
                  </button>
                ))}
              </div>
            </FilterBar>

            {filteredRoles.length === 0 ? (
              <EmptyState
                icon="lock"
                title="No matching roles"
                description="Clear the search filter or scope selection to view all canonical roles."
              />
            ) : (
              <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                {filteredRoles.map((role) => (
                  <section
                    key={role.role_id}
                    className="flex flex-col justify-between rounded-lg border border-slate-200/90 bg-white p-5 shadow-[0_1px_2px_rgba(15,23,42,0.04)]"
                  >
                    <div>
                      <div className="flex items-start justify-between gap-3">
                        <div>
                          <div className="flex flex-wrap items-center gap-2">
                            <h3 className="text-base font-semibold text-slate-900">
                              {role.role_name}
                            </h3>
                            <SemanticBadge
                              tone={
                                role.scope === "Platform"
                                  ? "indigo"
                                  : role.scope === "Hospital"
                                    ? "info"
                                    : "success"
                              }
                            >
                              {role.scope ?? "Hospital"} Scope
                            </SemanticBadge>
                          </div>
                          <p className="mt-1.5 text-xs leading-relaxed text-slate-600">
                            {role.description}
                          </p>
                        </div>
                        <span className="shrink-0 rounded-md border border-slate-200 bg-slate-50 px-2.5 py-1 text-xs font-semibold tabular-nums text-slate-800">
                          {formatNumber(role.user_count)}{" "}
                          {role.user_count === 1 ? "user" : "users"}
                        </span>
                      </div>

                      <dl className="mt-4 grid grid-cols-1 gap-2 rounded-md border border-slate-100 bg-slate-50/70 p-3 text-xs sm:grid-cols-3">
                        <div>
                          <dt className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                            Identity Provider
                          </dt>
                          <dd className="mt-0.5 font-medium text-slate-800">
                            {role.identity_provider ?? "Entra ID"}
                          </dd>
                        </div>
                        <div>
                          <dt className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                            MFA Policy
                          </dt>
                          <dd className="mt-0.5 font-medium">
                            {role.mfa_required !== false ? (
                              <span className="text-teal-700">Mandatory (amr=mfa)</span>
                            ) : (
                              <span className="text-slate-600">External ID Standard</span>
                            )}
                          </dd>
                        </div>
                        <div>
                          <dt className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                            Portal
                          </dt>
                          <dd className="mt-0.5 font-medium text-slate-800">
                            {role.portal ?? "Portal"}
                          </dd>
                        </div>
                      </dl>

                      <div className="mt-4">
                        <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                          Enforced Permissions ({role.permissions.length})
                        </p>
                        <div className="mt-2 flex flex-wrap gap-1.5">
                          {role.permissions.map((perm) => {
                            const matched =
                              normalizedSearch.length > 0 &&
                              perm.toLowerCase().includes(normalizedSearch);
                            return (
                              <span
                                key={perm}
                                className={`rounded border px-2 py-0.5 font-mono text-[11px] ${
                                  matched
                                    ? "border-indigo-300 bg-indigo-50 font-semibold text-indigo-800"
                                    : "border-slate-200 bg-slate-50 text-slate-700"
                                }`}
                              >
                                {perm}
                              </span>
                            );
                          })}
                        </div>
                      </div>

                      {role.restrictions && (
                        <p className="mt-4 rounded-md border border-amber-200/80 bg-amber-50/60 px-3 py-2 text-[11px] leading-relaxed text-amber-950">
                          <span className="font-semibold">Enforcement boundary: </span>
                          {role.restrictions}
                        </p>
                      )}
                    </div>

                    <div className="mt-4 flex items-center justify-between border-t border-slate-100 pt-3 text-xs">
                      <Link
                        to={`/platform/people?role=${encodeURIComponent(role.role_name)}`}
                        className="font-semibold text-indigo-700 hover:underline"
                      >
                        Inspect {role.role_name} users →
                      </Link>
                      {role.role_name === "HospitalAdmin" && (
                        <Link
                          to="/platform/people?tab=admins"
                          className="font-semibold text-teal-700 hover:underline"
                        >
                          Manage HospitalAdmins →
                        </Link>
                      )}
                    </div>
                  </section>
                ))}
              </div>
            )}
          </div>
        )}

        {/* TAB 2: PERMISSION MATRIX */}
        {activeTab === "matrix" && (
          <div className="overflow-hidden rounded-lg border border-slate-200/90 bg-white shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
            <div className="border-b border-slate-200 bg-slate-50/70 px-5 py-3.5">
              <h3 className="text-sm font-semibold text-slate-900">
                Server-Enforced Capability &amp; Tenant Isolation Matrix
              </h3>
              <p className="mt-0.5 text-xs text-slate-500">
                Enforced via FastAPI dependencies against database{" "}
                <code className="rounded bg-slate-200/60 px-1">UserRole</code> and{" "}
                <code className="rounded bg-slate-200/60 px-1">HospitalMembership</code>. Never
                relies on JWT claims or client checks alone.
              </p>
            </div>
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
                <thead className="bg-slate-50 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                  <tr>
                    <th className="px-4 py-3">Domain</th>
                    <th className="px-4 py-3">Capability / Boundary</th>
                    <th className="px-4 py-3">SuperAdmin</th>
                    <th className="px-4 py-3">HospitalAdmin</th>
                    <th className="px-4 py-3">Doctor</th>
                    <th className="px-4 py-3">Patient</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {CAPABILITY_MATRIX.map((row) => (
                    <tr key={row.capability} className="hover:bg-slate-50/70">
                      <td className="whitespace-nowrap px-4 py-3 font-semibold text-slate-500">
                        {row.domain}
                      </td>
                      <td className="px-4 py-3">
                        <p className="font-semibold text-slate-900">{row.capability}</p>
                        <p className="mt-0.5 text-[11px] text-slate-500">{row.description}</p>
                      </td>
                      <td className="px-4 py-3">
                        <MatrixCell value={row.SuperAdmin} />
                      </td>
                      <td className="px-4 py-3">
                        <MatrixCell value={row.HospitalAdmin} />
                      </td>
                      <td className="px-4 py-3">
                        <MatrixCell value={row.Doctor} />
                      </td>
                      <td className="px-4 py-3">
                        <MatrixCell value={row.Patient} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {/* TAB 3: ROLE ASSIGNMENTS OVERVIEW */}
        {activeTab === "assignments" && (
          <div className="space-y-4">
            <div className="rounded-lg border border-teal-200/80 bg-teal-50/60 px-4 py-3 text-xs text-teal-950">
              <strong>Privilege safeguards:</strong> Administrators cannot modify or escalate their
              own roles. <strong>SuperAdmin cannot be assigned from this UI</strong> — SuperAdmin
              provisioning requires the dedicated privileged Entra OID bootstrap/CLI workflow.
              Removing the last active SuperAdmin is blocked at the API layer, and SuperAdmin
              accounts are kept strictly separate from HospitalAdmin memberships.
            </div>

            <FilterBar
              searchValue={assignmentSearch}
              onSearchChange={setAssignmentSearch}
              searchLabel="Search role assignments"
              searchPlaceholder="Search by user name, email, role, or hospital scope..."
              hasActiveFilters={Boolean(assignmentSearch.trim() || assignmentRoleFilter)}
              onReset={() => {
                setAssignmentSearch("");
                setAssignmentRoleFilter("");
              }}
            >
              <select
                aria-label="Filter assignments by role"
                value={assignmentRoleFilter}
                onChange={(e) => setAssignmentRoleFilter(e.target.value)}
                className="rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700"
              >
                <option value="">All roles</option>
                {CANONICAL_ROLES.map((r) => (
                  <option key={r} value={r}>
                    {r}
                  </option>
                ))}
              </select>
            </FilterBar>

            {filteredAssignments.length === 0 ? (
              <EmptyState
                icon="users"
                title="No matching role assignments"
                description="No provisioned users match your filter criteria."
              />
            ) : (
              <div className="overflow-hidden rounded-lg border border-slate-200/90 bg-white shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
                <div className="overflow-x-auto">
                  <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
                    <thead className="bg-slate-50/90 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                      <tr>
                        <th className="px-4 py-3">User</th>
                        <th className="px-4 py-3">Account</th>
                        <th className="px-4 py-3">Assigned Roles</th>
                        <th className="px-4 py-3">Hospital Scope</th>
                        <th className="px-4 py-3 text-right">Manage Roles</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {filteredAssignments.map((item) => {
                        const eligibleToAdd = CANONICAL_ROLES.filter((r) => {
                          if (r === "SuperAdmin") return false;
                          if (item.account_status === "Pending") return false;
                          if (item.roles.includes(r)) return false;
                          if (r === "HospitalAdmin" && item.roles.includes("SuperAdmin")) {
                            return false;
                          }
                          if (r === "Patient") return item.identity_provider === "EntraExternalID";
                          return item.identity_provider === "EntraID";
                        });
                        return (
                          <tr key={item.user_id} className="hover:bg-slate-50/70">
                            <td className="px-4 py-3">
                              <div className="flex items-center gap-2">
                                <span className="font-semibold text-slate-900">
                                  {item.display_name}
                                </span>
                                {item.is_current_user && (
                                  <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-semibold text-slate-600">
                                    You (Protected)
                                  </span>
                                )}
                              </div>
                              <p className="text-xs text-slate-500">{item.email || "—"}</p>
                            </td>
                            <td className="px-4 py-3">
                              <SemanticBadge>{item.account_status}</SemanticBadge>
                              <p className="mt-1 text-[11px] text-slate-400">
                                {item.identity_provider}
                              </p>
                            </td>
                            <td className="px-4 py-3">
                              <div className="flex flex-wrap gap-1.5">
                                {item.roles.length === 0 ? (
                                  <span className="text-xs text-slate-400">None</span>
                                ) : (
                                  item.roles.map((r) => (
                                    <span
                                      key={r}
                                      className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-slate-50 px-2 py-0.5 text-xs font-medium text-slate-800"
                                    >
                                      {r}
                                      {!item.is_current_user && (
                                        <button
                                          type="button"
                                          aria-label={`Revoke ${r} from ${item.display_name}`}
                                          onClick={() =>
                                            setPendingRoleChange({
                                              mode: "revoke",
                                              userId: item.user_id,
                                              displayName: item.display_name,
                                              role: r as RoleName,
                                            })
                                          }
                                          className="rounded p-0.5 text-slate-400 hover:bg-rose-100 hover:text-rose-700"
                                        >
                                          <AdminIcon name="close" className="h-3 w-3" />
                                        </button>
                                      )}
                                    </span>
                                  ))
                                )}
                              </div>
                            </td>
                            <td className="px-4 py-3 text-xs text-slate-600">
                              {item.roles.includes("SuperAdmin") && (
                                <span className="inline-block rounded bg-indigo-50 px-1.5 py-0.5 text-[11px] font-medium text-indigo-700">
                                  Platform-wide
                                </span>
                              )}
                              {item.hospital_scopes.length > 0 ? (
                                <ul className="mt-1 space-y-0.5 text-[11px]">
                                  {item.hospital_scopes.slice(0, 3).map((s) => (
                                    <li key={s}>{s}</li>
                                  ))}
                                </ul>
                              ) : !item.roles.includes("SuperAdmin") ? (
                                <span className="text-slate-400">No active hospital scope</span>
                              ) : null}
                            </td>
                            <td className="whitespace-nowrap px-4 py-3 text-right">
                              {item.is_current_user ? (
                                <span className="text-xs text-slate-400">Self-protected</span>
                              ) : eligibleToAdd.length === 0 ? (
                                <span className="text-xs text-slate-400">All eligible assigned</span>
                              ) : (
                                <select
                                  aria-label={`Assign role to ${item.display_name}`}
                                  defaultValue=""
                                  onChange={(e) => {
                                    const nextRole = e.target.value as RoleName;
                                    e.target.value = "";
                                    if (!nextRole) return;
                                    setPendingRoleChange({
                                      mode: "assign",
                                      userId: item.user_id,
                                      displayName: item.display_name,
                                      role: nextRole,
                                    });
                                  }}
                                  className="rounded-md border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-indigo-700"
                                >
                                  <option value="">+ Grant role...</option>
                                  {eligibleToAdd.map((r) => (
                                    <option key={r} value={r}>
                                      Grant {r}
                                    </option>
                                  ))}
                                </select>
                              )}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </div>
        )}

        {/* TAB 4: ROLE AUDIT HISTORY */}
        {activeTab === "audit" && (
          <div className="overflow-hidden rounded-lg border border-slate-200/90 bg-white shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 bg-slate-50/70 px-5 py-3">
              <div>
                <h3 className="text-sm font-semibold text-slate-900">
                  Role, Provisioning &amp; Access Audit Trail
                </h3>
                <p className="text-xs text-slate-500">
                  Live immutable records from <code>dbo.AuditEvent</code>.
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-1.5">
                {(
                  [
                    ["all", "All Events"],
                    ["provisioning", "Role & Membership Changes"],
                    ["authz", "Auth & Denials"],
                  ] as const
                ).map(([key, label]) => (
                  <button
                    key={key}
                    type="button"
                    onClick={() => setEventFilter(key)}
                    className={`rounded-md px-2.5 py-1 text-xs font-semibold transition-colors ${
                      eventFilter === key
                        ? "bg-[#0B1528] text-white"
                        : "border border-slate-200 bg-white text-slate-600 hover:bg-slate-100"
                    }`}
                  >
                    {label}
                  </button>
                ))}
                <Link
                  to="/platform/audit-logs"
                  className="ml-2 text-xs font-semibold text-indigo-700 hover:underline"
                >
                  Full Audit Console →
                </Link>
              </div>
            </div>
            {filteredEvents.length === 0 ? (
              <div className="p-6">
                <EmptyState
                  icon="shieldCheck"
                  title="No matching role audit events"
                  description="Role grants, revocations, and authorization denials will appear here."
                />
              </div>
            ) : (
              <div className="divide-y divide-slate-100">
                {filteredEvents.map((ev) => (
                  <div
                    key={ev.audit_event_id}
                    className="flex flex-wrap items-start justify-between gap-4 px-5 py-3 text-xs"
                  >
                    <div className="min-w-0 flex-1 space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <SemanticBadge
                          tone={
                            ev.outcome === "Denied" || ev.outcome === "Failure"
                              ? "danger"
                              : "info"
                          }
                        >
                          {ev.event_type}
                        </SemanticBadge>
                        <span className="text-slate-400">
                          {ev.entity_name} {ev.entity_id ? `#${ev.entity_id}` : ""}
                        </span>
                      </div>
                      <p className="text-slate-700">{ev.event_summary}</p>
                    </div>
                    <span className="shrink-0 tabular-nums text-slate-400">
                      {formatDateTime(ev.occurred_at)}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </div>

      {/* Confirm Role Grant / Revoke */}
      <ConfirmDialog
        open={pendingRoleChange !== null}
        title={
          pendingRoleChange?.mode === "assign"
            ? `Grant ${pendingRoleChange.role} Role`
            : `Revoke ${pendingRoleChange?.role ?? ""} Role`
        }
        description={
          pendingRoleChange
            ? `${pendingRoleChange.mode === "assign" ? "Assign" : "Remove"} ${pendingRoleChange.role} for ${pendingRoleChange.displayName}?`
            : ""
        }
        consequence={
          pendingRoleChange?.role === "SuperAdmin"
            ? pendingRoleChange.mode === "assign"
              ? "Grants platform-wide SuperAdmin governance privileges with mandatory MFA. Recorded permanently in AuditEvent."
              : "Revokes platform-wide SuperAdmin governance privileges. Blocked if this is the last active SuperAdmin."
            : pendingRoleChange?.mode === "revoke"
              ? "Removes the role and deactivates any hospital memberships bound to this role."
              : "Enables this canonical role on the user account and records an immutable audit event."
        }
        tone={
          pendingRoleChange?.mode === "revoke" || pendingRoleChange?.role === "SuperAdmin"
            ? "warning"
            : "primary"
        }
        confirmLabel={pendingRoleChange?.mode === "assign" ? "Grant Role" : "Revoke Role"}
        pending={roleMutation.isPending}
        onCancel={() => setPendingRoleChange(null)}
        onConfirm={() => {
          if (!pendingRoleChange) return;
          roleMutation.mutate({
            mode: pendingRoleChange.mode,
            userId: pendingRoleChange.userId,
            role: pendingRoleChange.role,
          });
        }}
      />
    </div>
  );
}
