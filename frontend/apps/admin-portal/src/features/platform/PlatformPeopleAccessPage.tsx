import { ApiRequestError } from "@mediconnect/api-client";
import type {
  PlatformEmailDeliveryState,
  PlatformEntraInvitationState,
  PlatformHospitalAdminMembershipItem,
  PlatformInvitationLifecycleStage,
  PlatformInvitationRedemptionCheckResponse,
  PlatformRedemptionState,
  PlatformUserSummary,
  RoleName,
} from "@mediconnect/shared-types";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useAdminAuth } from "../../auth/useAdminAuth";
import { AdminIcon } from "../../components/AdminIcon";
import {
  ConfirmDialog,
  DetailDrawer,
  EmptyState,
  ErrorState,
  FilterBar,
  formatDateTime,
  formatNumber,
  FormModal,
  PageHeader,
  PaginationBar,
  SegmentedTabs,
  SemanticBadge,
  SortableHeader,
  TableSkeleton,
} from "./components/PlatformPrimitives";
import { useToast } from "./components/ToastProvider";
import {
  checkPlatformHospitalAdminRedemption,
  createNewPlatformHospitalAdminInvitation,
  deletePendingPlatformHospitalAdminInvitation,
  deletePendingPlatformUserAccount,
  deprovisionPlatformUser,
  extractPlatformError,
  fetchPlatformHospitalAdmins,
  fetchPlatformHospitals,
  fetchPlatformInvitationCircuitBreaker,
  fetchPlatformUserDetail,
  fetchPlatformUserEntraStatus,
  fetchPlatformUsers,
  invitePlatformHospitalAdmin,
  platformKeys,
  reactivatePlatformUser,
  resendPlatformHospitalAdminBrandedEmail,
  resendPlatformHospitalAdminInvitation,
  resetPlatformInvitationCircuitBreaker,
  restorePlatformUser,
  revokePlatformHospitalAdmin,
  setPlatformHospitalAdminActive,
  suspendPlatformUser,
} from "./platformApi";

type PeopleTab = "users" | "admins";
type UserLifecycleAction = "reactivate" | "suspend" | "deprovision";

const TENANT_BLOCKED_UI_MESSAGE =
  "Microsoft Entra has temporarily blocked guest invitations for this directory. Your invitation has not been submitted. Contact your Entra administrator or Microsoft Support.";

const CANONICAL_ROLES: readonly RoleName[] = [
  "SuperAdmin",
  "HospitalAdmin",
  "Doctor",
  "Patient",
];

function deriveLifecycleStage(
  item: PlatformHospitalAdminMembershipItem,
): PlatformInvitationLifecycleStage {
  if (item.lifecycle_stage) return item.lifecycle_stage;
  if (item.identity_linked) {
    if (item.account_status === "Deprovisioned") return "Deprovisioned";
    if (item.account_status === "Suspended" || item.account_status === "Disabled") {
      return "Suspended";
    }
    if (item.is_active && item.account_status === "Active") return "Membership Active";
    return "Identity Verified";
  }
  if (item.invitation_status === "Revoked") return "Revoked";
  if (item.invitation_status === "Expired") return "Expired";
  if (item.delivery_status === "delivery_failed" || item.invitation_status === "Failed") {
    return "Delivery Failed";
  }
  if (item.delivery_status === "invitation_redeemed") return "Invitation Redeemed";
  if (item.delivery_status === "invitation_created") return "Invitation Sent";
  if (item.delivery_status === "graph_request_accepted") return "Delivery Pending";
  return "Created";
}

function lifecycleBadgeTone(
  stage: PlatformInvitationLifecycleStage,
): "success" | "warning" | "danger" | "info" | "indigo" | "neutral" {
  switch (stage) {
    case "Membership Active":
      return "success";
    case "Delivery Failed":
    case "Revoked":
    case "Deprovisioned":
      return "danger";
    case "Expired":
    case "Created":
    case "Suspended":
      return "warning";
    case "Invitation Sent":
    case "Delivery Pending":
      return "info";
    case "Invitation Redeemed":
    case "Identity Verified":
      return "indigo";
  }
}

function accountStatusTone(
  status: string,
): "success" | "warning" | "danger" | "info" | "indigo" | "neutral" {
  switch (status) {
    case "Active":
      return "success";
    case "Deprovisioned":
      return "danger";
    case "Suspended":
    case "Disabled":
    case "Pending":
      return "warning";
    default:
      return "neutral";
  }
}

function maskEntraIdForDisplay(subjectId?: string | null): string {
  if (!subjectId) return "Not yet assigned by Microsoft Entra";
  const cleaned = subjectId.trim();
  if (!cleaned || cleaned.startsWith("pending-invite:")) {
    return "Not yet assigned by Microsoft Entra";
  }
  if (cleaned.length <= 14) return cleaned;
  return `${cleaned.slice(0, 8)}-****-****-${cleaned.slice(-6)}`;
}

function isTenantBlockedItem(item: PlatformHospitalAdminMembershipItem): boolean {
  if (item.tenant_invitations_blocked) return true;
  const detail = (item.delivery_detail ?? "").toLowerCase();
  return detail.includes("blocked for this directory") && detail.includes("suspicious activity");
}

function deriveEntraStatus(item: PlatformHospitalAdminMembershipItem): PlatformEntraInvitationState {
  if (item.entra_invitation_status) return item.entra_invitation_status;
  if (item.identity_linked || item.delivery_status === "invitation_redeemed") return "Redeemed";
  if (item.invitation_record_status === "Revoked" || item.invitation_status === "Revoked") {
    return "Revoked";
  }
  if (item.invitation_record_status === "Expired" || item.invitation_status === "Expired") {
    return "Expired";
  }
  if (item.graph_invitation_id) return "Submitted";
  if (item.delivery_status === "delivery_failed" || item.invitation_status === "Failed") {
    return "SubmissionFailed";
  }
  return "NotSubmitted";
}

function entraStatusLabel(state: PlatformEntraInvitationState): string {
  switch (state) {
    case "Submitted":
      return "Submitted to Entra";
    case "SubmissionFailed":
      return "Submission Failed";
    case "Redeemed":
      return "Redeemed";
    case "Revoked":
      return "Revoked";
    case "Expired":
      return "Expired";
    default:
      return "Not Submitted";
  }
}

function entraStatusTone(
  state: PlatformEntraInvitationState,
): "success" | "warning" | "danger" | "info" | "indigo" | "neutral" {
  switch (state) {
    case "Redeemed":
      return "indigo";
    case "Submitted":
      return "info";
    case "SubmissionFailed":
    case "Revoked":
      return "danger";
    case "Expired":
    case "NotSubmitted":
    default:
      return "warning";
  }
}

function deriveEmailDeliveryState(
  item: PlatformHospitalAdminMembershipItem,
): PlatformEmailDeliveryState {
  if (item.email_delivery_state) return item.email_delivery_state;
  if (item.delivery_status === "delivery_failed" && !item.graph_invitation_id) return "NotSent";
  if (item.delivery_status === "not_configured") return "NotConfigured";
  if (item.delivery_status === "invitation_created") return "GraphNative";
  if (item.delivery_status === "invitation_redeemed" || item.identity_linked) return "Sent";
  return "NotSent";
}

function emailDeliveryStateLabel(state: PlatformEmailDeliveryState): string {
  switch (state) {
    case "Sent":
      return "Branded Email Sent";
    case "Pending":
      return "Delivery Pending";
    case "Failed":
      return "Email Failed";
    case "NotConfigured":
      return "Provider Not Configured";
    case "GraphNative":
      return "Graph Native";
    default:
      return "Not Sent";
  }
}

function emailDeliveryStateTone(
  state: PlatformEmailDeliveryState,
): "success" | "warning" | "danger" | "info" | "indigo" | "neutral" {
  switch (state) {
    case "Sent":
      return "success";
    case "GraphNative":
    case "Pending":
      return "info";
    case "Failed":
      return "danger";
    case "NotConfigured":
      return "warning";
    default:
      return "neutral";
  }
}

function deriveRedemptionState(item: PlatformHospitalAdminMembershipItem): PlatformRedemptionState {
  if (item.redemption_status) return item.redemption_status;
  if (item.identity_linked || item.delivery_status === "invitation_redeemed") return "Redeemed";
  if (item.invitation_record_status === "Revoked" || item.invitation_status === "Revoked") {
    return "Revoked";
  }
  if (item.invitation_record_status === "Expired" || item.invitation_status === "Expired") {
    return "Expired";
  }
  if (item.graph_invitation_id) return "Pending";
  return "NotApplicable";
}

function redemptionStateLabel(state: PlatformRedemptionState): string {
  switch (state) {
    case "Redeemed":
      return "Redeemed";
    case "Pending":
      return "Pending Redemption";
    case "Expired":
      return "Expired";
    case "Revoked":
      return "Revoked";
    default:
      return "Not Submitted";
  }
}

function getInvitationStatusBanner(item: PlatformHospitalAdminMembershipItem): {
  tone: "success" | "warning" | "danger" | "info";
  title: string;
  body: string;
} {
  const stage = deriveLifecycleStage(item);
  if (stage === "Membership Active") {
    return {
      tone: "success",
      title: "HospitalAdmin membership active",
      body: `Verified Microsoft Entra identity linked and active for ${item.hospital_name} (${item.hospital_code}).`,
    };
  }
  if (stage === "Deprovisioned") {
    return {
      tone: "danger",
      title: "Account soft-deprovisioned",
      body: "Active login and hospital access have been removed while preserving identity, invitation, clinical, and audit history. Use Restore Account to explicitly reactivate eligible hospital memberships.",
    };
  }
  if (stage === "Suspended") {
    return {
      tone: "warning",
      title: "Account suspended",
      body: "MediConnect authentication is blocked while preserving role and membership records. Use Reactivate Account after compliance review.",
    };
  }
  if (isTenantBlockedItem(item)) {
    return {
      tone: "danger",
      title: "Microsoft Entra directory invitation block",
      body: TENANT_BLOCKED_UI_MESSAGE,
    };
  }
  const emailState = deriveEmailDeliveryState(item);
  if (
    item.graph_invitation_id &&
    !item.identity_linked &&
    (emailState === "Failed" || emailState === "NotConfigured")
  ) {
    return {
      tone: "warning",
      title:
        emailState === "NotConfigured"
          ? "Invitation created — branded email provider not configured"
          : "Invitation created — email delivery failed",
      body:
        item.email_delivery_detail ||
        "Microsoft Graph created the B2B invitation, but the branded MediConnect email could not be sent. Use Resend Branded Email to retry delivery without creating a duplicate Graph invitation.",
    };
  }
  if (stage === "Delivery Failed") {
    return {
      tone: "danger",
      title: "Invitation submission failed",
      body:
        item.delivery_detail ||
        "Microsoft Graph rejected the invitation submission. No invitation email was sent.",
    };
  }
  if (stage === "Revoked") {
    return {
      tone: "danger",
      title: "Invitation revoked",
      body: "This invitation has been revoked. The recipient cannot redeem it or activate hospital access.",
    };
  }
  if (stage === "Expired") {
    return {
      tone: "warning",
      title: "Invitation expired",
      body: "This invitation has passed its expiry window. Use Create New Invitation to submit a new invitation via Microsoft Entra ID.",
    };
  }
  if (stage === "Identity Verified") {
    return {
      tone: "info",
      title: "Identity verified; awaiting activation",
      body: "The invitee's Microsoft Entra Object ID is verified, and the membership is currently inactive.",
    };
  }
  if (stage === "Invitation Redeemed") {
    return {
      tone: "info",
      title: "Invitation redeemed — waiting for MediConnect sign-in",
      body: "Microsoft Entra indicates this guest invitation was redeemed. HospitalAdmin access will activate automatically once the user signs in to MediConnect with MFA.",
    };
  }
  if (stage === "Invitation Sent" || stage === "Delivery Pending") {
    return {
      tone: "info",
      title: "Invitation successfully submitted to Microsoft Entra — waiting for recipient redemption",
      body: "Microsoft Graph accepted the B2B invitation request. Access activates automatically only after Entra redemption and MFA sign-in.",
    };
  }
  return {
    tone: "warning",
    title: "Invitation created locally only (email delivery not configured)",
    body: "Microsoft Graph delivery is not configured in this environment, so no invitation email was dispatched.",
  };
}

export function PlatformPeopleAccessPage() {
  const queryClient = useQueryClient();
  const { principal } = useAdminAuth();
  const { pushToast } = useToast();
  const [searchParams, setSearchParams] = useSearchParams();

  const tabParam = searchParams.get("tab");
  const initialTab: PeopleTab = tabParam === "admins" ? "admins" : "users";
  const [activeTab, setActiveTab] = useState<PeopleTab>(initialTab);

  // All Users filters
  const [userSearch, setUserSearch] = useState(searchParams.get("search") ?? "");
  const [roleFilter, setRoleFilter] = useState(searchParams.get("role") ?? "");
  const [statusFilter, setStatusFilter] = useState(searchParams.get("account_status") ?? "");
  const [providerFilter, setProviderFilter] = useState("");
  const [hospitalFilter, setHospitalFilter] = useState(searchParams.get("hospital_id") ?? "");
  const [linkedFilter, setLinkedFilter] = useState("");
  const [userSortBy, setUserSortBy] = useState("user_id");
  const [userSortDir, setUserSortDir] = useState<"asc" | "desc">("asc");
  const [userPage, setUserPage] = useState(1);

  // Hospital Admins filters
  const [adminSearch, setAdminSearch] = useState("");
  const [adminHospitalFilter, setAdminHospitalFilter] = useState("");
  const [invitationFilter, setInvitationFilter] = useState(
    searchParams.get("invitation_status") ?? "",
  );
  const [adminSortBy, setAdminSortBy] = useState("hospital_name");
  const [adminSortDir, setAdminSortDir] = useState<"asc" | "desc">("asc");
  const [adminPage, setAdminPage] = useState(1);

  // Selected user / invitation detail drawer
  const [selectedUserId, setSelectedUserId] = useState<number | null>(null);

  // Invite HospitalAdmin modal
  const [inviteOpen, setInviteOpen] = useState(false);
  const [invitePhone, setInvitePhone] = useState("");
  const [inviteAuthMethod, setInviteAuthMethod] = useState<
    "local_password_google" | "microsoft_graph_b2b"
  >("local_password_google");
  const [inviteHospitalId, setInviteHospitalId] = useState("");
  const [inviteName, setInviteName] = useState("");
  const [inviteEmail, setInviteEmail] = useState("");

  // Confirmation dialogs & Restore Account modal
  const [userConfirm, setUserConfirm] = useState<{
    user: PlatformUserSummary;
    action: UserLifecycleAction;
  } | null>(null);
  const [restoreTarget, setRestoreTarget] = useState<PlatformUserSummary | null>(null);
  const [restoreReason, setRestoreReason] = useState("");
  const [restoreMembershipIds, setRestoreMembershipIds] = useState<number[]>([]);
  const [adminConfirm, setAdminConfirm] = useState<{
    membership: PlatformHospitalAdminMembershipItem;
    action: "activate" | "deactivate" | "revoke";
  } | null>(null);
  const [deletePendingTarget, setDeletePendingTarget] =
    useState<PlatformHospitalAdminMembershipItem | null>(null);
  const [deleteOrphanTarget, setDeleteOrphanTarget] = useState<PlatformUserSummary | null>(null);
  const [deletePendingReason, setDeletePendingReason] = useState("");
  const [deletePendingEntra, setDeletePendingEntra] = useState(false);
  const [deprovisionEntra, setDeprovisionEntra] = useState(false);
  const [redemptionChecks, setRedemptionChecks] = useState<
    Record<number, PlatformInvitationRedemptionCheckResponse>
  >({});

  const switchTab = (next: PeopleTab) => {
    setActiveTab(next);
    const updated = new URLSearchParams(searchParams);
    updated.set("tab", next);
    setSearchParams(updated, { replace: true });
  };

  // Fetch hospitals list for filter dropdowns & invite modal
  const hospitalsQuery = useQuery({
    queryKey: platformKeys.hospitals({
      page: "1",
      page_size: "100",
      sort_by: "hospital_name",
      sort_dir: "asc",
    }),
    queryFn: () =>
      fetchPlatformHospitals({
        page: "1",
        page_size: "100",
        sort_by: "hospital_name",
        sort_dir: "asc",
      }),
  });

  // Users query
  const userParams: Record<string, string> = {
    page: String(userPage),
    page_size: "15",
    sort_by: userSortBy,
    sort_dir: userSortDir,
  };
  if (userSearch.trim()) userParams.search = userSearch.trim();
  if (roleFilter) userParams.role = roleFilter;
  if (statusFilter) userParams.account_status = statusFilter;
  if (providerFilter) userParams.identity_provider = providerFilter;
  if (hospitalFilter) userParams.hospital_id = hospitalFilter;
  if (linkedFilter) userParams.identity_linked = linkedFilter;

  const usersQuery = useQuery({
    queryKey: platformKeys.users(userParams),
    queryFn: () => fetchPlatformUsers(userParams),
    enabled: activeTab === "users",
  });

  // Hospital Admins query
  const adminParams: Record<string, string> = {
    page: String(adminPage),
    page_size: "15",
    sort_by: adminSortBy,
    sort_dir: adminSortDir,
  };
  if (adminSearch.trim()) adminParams.search = adminSearch.trim();
  if (adminHospitalFilter) adminParams.hospital_id = adminHospitalFilter;
  if (invitationFilter) adminParams.invitation_status = invitationFilter;

  const adminsQuery = useQuery({
    queryKey: platformKeys.hospitalAdmins(adminParams),
    queryFn: () => fetchPlatformHospitalAdmins(adminParams),
    enabled: activeTab === "admins",
  });

  // User / Invitation Detail Drawer query
  const detailQuery = useQuery({
    queryKey: platformKeys.userDetail(selectedUserId ?? 0),
    queryFn: () => fetchPlatformUserDetail(selectedUserId ?? 0),
    enabled: selectedUserId !== null,
  });

  const invalidatePeople = async (targetUserId?: number) => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: platformKeys.usersAll }),
      queryClient.invalidateQueries({ queryKey: platformKeys.hospitalAdminsAll }),
      queryClient.invalidateQueries({ queryKey: platformKeys.dashboardAll }),
      queryClient.invalidateQueries({ queryKey: platformKeys.roles }),
      queryClient.invalidateQueries({ queryKey: platformKeys.notifications }),
      ...(targetUserId
        ? [
            queryClient.invalidateQueries({ queryKey: platformKeys.userDetail(targetUserId) }),
            queryClient.invalidateQueries({
              queryKey: ["platform", "user-entra-status", targetUserId],
            }),
          ]
        : []),
    ]);
  };

  // Mutations
  const entraStatusQuery = useQuery({
    queryKey: ["platform", "user-entra-status", selectedUserId],
    queryFn: () => fetchPlatformUserEntraStatus(selectedUserId!),
    enabled: false,
  });

  const userLifecycleMutation = useMutation({
    mutationFn: ({
      userId,
      action,
      reason,
      deleteFromEntra,
    }: {
      userId: number;
      action: UserLifecycleAction;
      reason?: string;
      deleteFromEntra?: boolean;
    }) => {
      if (action === "suspend") return suspendPlatformUser(userId, { reason });
      if (action === "deprovision") {
        return deprovisionPlatformUser(userId, {
          confirm: true,
          reason: reason ?? "Administrative deprovisioning",
          delete_from_entra: Boolean(deleteFromEntra),
        });
      }
      return reactivatePlatformUser(userId, { reason });
    },
    onSuccess: async (updated) => {
      await invalidatePeople(updated.user_id);
      setUserConfirm(null);
      setDeprovisionEntra(false);
      const entraNote = updated.entra_cleanup_detail ? ` ${updated.entra_cleanup_detail}` : "";
      pushToast({
        tone: updated.entra_cleanup_status === "failed" ? "warning" : "success",
        title: "Account status updated",
        description: `${updated.display_name} is now ${updated.account_status}.${entraNote}`,
      });
    },
    onError: (err) => {
      pushToast({
        tone: "error",
        title: "Account update failed",
        description: extractPlatformError(err, "Unable to update account status."),
      });
    },
  });

  const deletePendingMutation = useMutation({
    mutationFn: (input: {
      membershipId: number;
      reason: string;
      deleteFromEntra: boolean;
    }) =>
      deletePendingPlatformHospitalAdminInvitation(input.membershipId, {
        confirm: true,
        reason: input.reason,
        delete_from_entra: input.deleteFromEntra,
      }),
    onSuccess: async (res) => {
      if (selectedUserId === res.user_id && res.user_deleted) {
        setSelectedUserId(null);
      }
      await invalidatePeople(res.user_deleted ? undefined : res.user_id);
      setDeletePendingTarget(null);
      setDeletePendingReason("");
      setDeletePendingEntra(false);
      const entraNote = res.entra_cleanup_detail ? ` ${res.entra_cleanup_detail}` : "";
      pushToast({
        tone: res.entra_cleanup_status === "failed" ? "warning" : "success",
        title: "Pending invitation deleted",
        description: `Removed ${res.invitations_deleted} pending invitation(s) and membership #${res.membership_id}.${entraNote}`,
      });
    },
    onError: (err) => {
      pushToast({
        tone: "error",
        title: "Delete pending invitation failed",
        description: extractPlatformError(err, "Unable to delete pending invitation."),
      });
    },
  });

  const deleteOrphanMutation = useMutation({
    mutationFn: (input: { userId: number; reason: string; deleteFromEntra: boolean }) =>
      deletePendingPlatformUserAccount(input.userId, {
        confirm: true,
        reason: input.reason,
        delete_from_entra: input.deleteFromEntra,
      }),
    onSuccess: async (res) => {
      if (selectedUserId === res.user_id) {
        setSelectedUserId(null);
      }
      queryClient.removeQueries({ queryKey: platformKeys.userDetail(res.user_id) });
      await invalidatePeople();
      await queryClient.invalidateQueries({ queryKey: platformKeys.hospitalsAll });
      setDeleteOrphanTarget(null);
      setDeletePendingReason("");
      setDeletePendingEntra(false);
      const entraNote = res.entra_cleanup_detail ? ` ${res.entra_cleanup_detail}` : "";
      pushToast({
        tone: res.entra_cleanup_status === "failed" ? "warning" : "success",
        title: "Pending user deleted",
        description: `Removed unused pending account #${res.user_id}.${entraNote}`,
      });
    },
    onError: (err) => {
      pushToast({
        tone: "error",
        title: "Delete pending user failed",
        description: extractPlatformError(err, "Unable to delete pending user."),
      });
    },
  });

  const restoreMutation = useMutation({
    mutationFn: ({
      userId,
      reason,
      membershipIds,
    }: {
      userId: number;
      reason: string;
      membershipIds: number[];
    }) =>
      restorePlatformUser(userId, {
        reason,
        membership_ids: membershipIds,
      }),
    onSuccess: async (updated) => {
      await invalidatePeople(updated.user_id);
      setRestoreTarget(null);
      setRestoreReason("");
      setRestoreMembershipIds([]);
      pushToast({
        tone: "success",
        title: "Account restored",
        description: `${updated.display_name} is now ${updated.account_status}. Only explicitly selected memberships were restored.`,
      });
    },
    onError: (err) => {
      pushToast({
        tone: "error",
        title: "Restore failed",
        description: extractPlatformError(err, "Unable to restore account."),
      });
    },
  });

  const createNewInviteMutation = useMutation({
    mutationFn: (membershipId: number) => createNewPlatformHospitalAdminInvitation(membershipId),
    onSuccess: async (res) => {
      await invalidatePeople(res.membership.user_id);
      pushToast({
        tone: res.email_delivery_status === "delivery_failed" ? "error" : "success",
        title:
          res.email_delivery_status === "delivery_failed"
            ? "New invitation submission failed"
            : "New invitation created",
        description: `${res.membership.email}: ${res.email_delivery_note}`,
      });
    },
    onError: (err) => {
      pushToast({
        tone: "error",
        title: "Create new invitation failed",
        description: extractPlatformError(err, "Unable to create new invitation."),
      });
    },
  });

  const inviteMutation = useMutation({
    mutationFn: () =>
      invitePlatformHospitalAdmin({
        hospital_id: Number(inviteHospitalId),
        full_name: inviteName.trim(),
        email: inviteEmail.trim(),
        phone_number: invitePhone.trim() || undefined,
        auth_method: inviteAuthMethod,
      }),
    onSuccess: async (res) => {
      await invalidatePeople(res.membership.user_id);
      setInviteOpen(false);
      setInviteHospitalId("");
      setInviteName("");
      setInviteEmail("");
      setInvitePhone("");
      setInviteAuthMethod("local_password_google");
      const failed = res.email_delivery_status === "delivery_failed";
      const notConfigured = res.email_delivery_status === "not_configured";
      const isLocal = inviteAuthMethod === "local_password_google";
      pushToast({
        tone: failed ? "error" : notConfigured ? "warning" : "success",
        title: failed
          ? "Invitation submission failed"
          : notConfigured
            ? "Invitation saved locally (email provider not configured)"
            : isLocal
              ? "HospitalAdmin activation email sent via SMTP"
              : "Invitation submitted to Microsoft Entra",
        description: `${res.membership.display_name} (${res.membership.hospital_name}): ${res.email_delivery_note}`,
      });
      setSelectedUserId(res.membership.user_id);
    },
  });

  const resendMutation = useMutation({
    mutationFn: (membershipId: number) => resendPlatformHospitalAdminInvitation(membershipId),
    retry: false,
    onSuccess: async (res) => {
      await invalidatePeople(res.membership.user_id);
      const failed = res.email_delivery_status === "delivery_failed";
      const notConfigured = res.email_delivery_status === "not_configured";
      const httpTag =
        failed && res.graph_http_status ? ` (HTTP ${res.graph_http_status})` : "";
      pushToast({
        tone: failed ? "error" : notConfigured ? "warning" : "success",
        title: failed
          ? `Invitation submission failed${httpTag}`
          : notConfigured
            ? "Microsoft Graph not configured"
            : "Invitation resubmitted to Microsoft Entra",
        description: `${res.membership.email}: ${res.email_delivery_note}`,
      });
    },
    onError: async (err) => {
      await invalidatePeople(selectedUserId ?? undefined);
      const apiErr = err instanceof ApiRequestError ? err : null;
      const isTenantBlocked = apiErr?.errorCode === "tenant_invitations_blocked";
      const httpTag = apiErr?.graphHttpStatus ? ` (Graph HTTP ${apiErr.graphHttpStatus})` : "";
      pushToast({
        tone: "error",
        title: isTenantBlocked
          ? `Invitation blocked by Microsoft Entra${httpTag}`
          : `Invitation submission failed${httpTag}`,
        description: extractPlatformError(err, "Unable to resend invitation."),
      });
    },
  });

  const resendBrandedEmailMutation = useMutation({
    mutationFn: (membershipId: number) => resendPlatformHospitalAdminBrandedEmail(membershipId),
    onSuccess: async (res) => {
      await invalidatePeople(res.membership.user_id);
      pushToast({
        tone: res.email_sent
          ? "success"
          : res.email_delivery_state === "NotConfigured"
            ? "warning"
            : "error",
        title: res.email_sent
          ? "Branded invitation email sent"
          : res.email_delivery_state === "NotConfigured"
            ? "Branded email provider not configured"
            : "Branded email delivery failed",
        description: res.detail,
      });
    },
    onError: (err) => {
      pushToast({
        tone: "error",
        title: "Resend branded email failed",
        description: extractPlatformError(err, "Unable to resend branded email."),
      });
    },
  });

  const circuitBreakerQuery = useQuery({
    queryKey: ["platform", "invitations", "circuit-breaker"],
    queryFn: () => fetchPlatformInvitationCircuitBreaker(),
    retry: false,
  });

  const resetCircuitBreakerMutation = useMutation({
    mutationFn: () => resetPlatformInvitationCircuitBreaker(),
    onSuccess: async (res) => {
      await queryClient.invalidateQueries({
        queryKey: ["platform", "invitations", "circuit-breaker"],
      });
      pushToast({
        tone: "info",
        title: "Local circuit breaker reset",
        description:
          res.note ??
          "Circuit breaker reset to CLOSED. Microsoft Entra unblock is not confirmed until the next invitation succeeds.",
      });
    },
    onError: (err) => {
      pushToast({
        tone: "error",
        title: "Circuit breaker reset failed",
        description: extractPlatformError(err, "Unable to reset local circuit breaker."),
      });
    },
  });

  const checkRedemptionMutation = useMutation({
    mutationFn: (membershipId: number) => checkPlatformHospitalAdminRedemption(membershipId),
    onSuccess: async (res) => {
      setRedemptionChecks((prev) => ({ ...prev, [res.membership.membership_id]: res }));
      await invalidatePeople(res.membership.user_id);
      pushToast({
        tone: "info",
        title: "Redemption status checked",
        description: res.detail ?? `Directory status: ${res.directory_status}`,
      });
    },
    onError: (err) => {
      pushToast({
        tone: "error",
        title: "Redemption status check failed",
        description: extractPlatformError(err, "Unable to check Entra redemption status."),
      });
    },
  });

  const adminMembershipMutation = useMutation({
    mutationFn: ({
      membershipId,
      action,
      reason,
    }: {
      membershipId: number;
      action: "activate" | "deactivate" | "revoke";
      reason?: string;
    }) => {
      if (action === "revoke") return revokePlatformHospitalAdmin(membershipId);
      return setPlatformHospitalAdminActive(
        membershipId,
        action === "activate",
        reason ? { reason } : undefined,
      );
    },
    onSuccess: async (updated) => {
      await invalidatePeople(updated.user_id);
      setAdminConfirm(null);
      pushToast({
        tone: "success",
        title: "Membership updated",
        description: `${updated.display_name} (${updated.hospital_code}) is now ${updated.is_active ? "Active" : updated.invitation_status}.`,
      });
    },
    onError: (err) => {
      pushToast({
        tone: "error",
        title: "Membership update failed",
        description: extractPlatformError(err, "Unable to update membership."),
      });
    },
  });

  const toggleUserSort = (col: string) => {
    if (userSortBy === col) setUserSortDir((d) => (d === "asc" ? "desc" : "asc"));
    else {
      setUserSortBy(col);
      setUserSortDir("asc");
    }
    setUserPage(1);
  };

  const toggleAdminSort = (col: string) => {
    if (adminSortBy === col) setAdminSortDir((d) => (d === "asc" ? "desc" : "asc"));
    else {
      setAdminSortBy(col);
      setAdminSortDir("asc");
    }
    setAdminPage(1);
  };

  const hospitals = hospitalsQuery.data?.items ?? [];
  const hasUserFilters = Boolean(
    userSearch.trim() ||
      roleFilter ||
      statusFilter ||
      providerFilter ||
      hospitalFilter ||
      linkedFilter,
  );
  const hasAdminFilters = Boolean(adminSearch.trim() || adminHospitalFilter || invitationFilter);

  const detail = detailQuery.data;
  const isSelfDetail = detail ? detail.user_id === principal?.user_id : false;
  const primaryInvitation = detail?.memberships?.[0] ?? null;
  const primaryBanner = primaryInvitation ? getInvitationStatusBanner(primaryInvitation) : null;

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Identity & Access Governance"
        title="People & Access"
        description="Manage platform user identities, Microsoft Entra ID B2B HospitalAdmin onboarding, delivery diagnostics, and account lifecycle controls."
        actions={
          <>
            <button
              type="button"
              onClick={() =>
                void (activeTab === "users" ? usersQuery.refetch() : adminsQuery.refetch())
              }
              className="inline-flex items-center gap-1.5 rounded-md border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              <AdminIcon name="refresh" className="h-3.5 w-3.5" />
              Refresh
            </button>
            <button
              type="button"
              onClick={() => {
                inviteMutation.reset();
                setInviteOpen(true);
              }}
              className="inline-flex items-center gap-1.5 rounded-md bg-indigo-700 px-3.5 py-1.5 text-xs font-semibold text-white shadow-xs hover:bg-indigo-800"
            >
              <AdminIcon name="plus" className="h-3.5 w-3.5" />
              Invite HospitalAdmin
            </button>
          </>
        }
      />

      <SegmentedTabs
        tabs={[
          {
            id: "users",
            label: "All Users & Identities",
            count: usersQuery.data?.total,
            icon: "users",
          },
          {
            id: "admins",
            label: "Hospital Administrators & Onboarding",
            count: adminsQuery.data?.total,
            icon: "userCheck",
          },
        ]}
        activeTab={activeTab}
        onChange={switchTab}
        ariaLabel="People and access views"
      />

      {/* TAB 1: ALL USERS & IDENTITIES */}
      {activeTab === "users" && (
        <div className="mc-tab-enter space-y-4">
          <FilterBar
            searchValue={userSearch}
            onSearchChange={(val) => {
              setUserSearch(val);
              setUserPage(1);
            }}
            searchLabel="Search users"
            searchPlaceholder="Search by name, email, Entra Object ID, role, or hospital..."
            hasActiveFilters={hasUserFilters}
            onReset={() => {
              setUserSearch("");
              setRoleFilter("");
              setStatusFilter("");
              setProviderFilter("");
              setHospitalFilter("");
              setLinkedFilter("");
              setUserPage(1);
            }}
          >
            <select
              aria-label="Filter users by role"
              value={roleFilter}
              onChange={(e) => {
                setRoleFilter(e.target.value);
                setUserPage(1);
              }}
              className="rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700"
            >
              <option value="">All roles</option>
              {CANONICAL_ROLES.map((r) => (
                <option key={r} value={r}>
                  {r}
                </option>
              ))}
            </select>
            <select
              aria-label="Filter users by account status"
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value);
                setUserPage(1);
              }}
              className="rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700"
            >
              <option value="">All statuses</option>
              <option value="Active">Active</option>
              <option value="Pending">Pending</option>
              <option value="Suspended">Suspended</option>
              <option value="Deprovisioned">Deprovisioned</option>
              <option value="Disabled">Disabled</option>
            </select>
            <select
              aria-label="Filter users by hospital"
              value={hospitalFilter}
              onChange={(e) => {
                setHospitalFilter(e.target.value);
                setUserPage(1);
              }}
              className="rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700"
            >
              <option value="">All hospitals</option>
              {hospitals.map((h) => (
                <option key={h.hospital_id} value={String(h.hospital_id)}>
                  {h.hospital_name}
                </option>
              ))}
            </select>
            <select
              aria-label="Filter users by provider"
              value={providerFilter}
              onChange={(e) => {
                setProviderFilter(e.target.value);
                setUserPage(1);
              }}
              className="rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700"
            >
              <option value="">All providers</option>
              <option value="EntraID">EntraID (Workforce)</option>
              <option value="EntraExternalID">EntraExternalID (Patient)</option>
            </select>
            <select
              aria-label="Filter users by identity linkage"
              value={linkedFilter}
              onChange={(e) => {
                setLinkedFilter(e.target.value);
                setUserPage(1);
              }}
              className="rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700"
            >
              <option value="">All identity states</option>
              <option value="true">Verified Entra OID</option>
              <option value="false">Awaiting Entra Redemption</option>
            </select>
          </FilterBar>

          {usersQuery.isLoading ? (
            <TableSkeleton rows={6} cols={6} />
          ) : usersQuery.isError ? (
            <ErrorState
              title="Unable to load user directory"
              description={extractPlatformError(usersQuery.error, "Failed to load platform users.")}
              onRetry={() => void usersQuery.refetch()}
            />
          ) : !usersQuery.data || usersQuery.data.items.length === 0 ? (
            <EmptyState
              icon="users"
              title="No matching user accounts"
              description="Adjust your search query or filters to inspect provisioned accounts."
            />
          ) : (
            <div className="overflow-hidden rounded-lg border border-slate-200/90 bg-white shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
              <div className="overflow-x-auto">
                <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
                  <thead className="bg-slate-50/90">
                    <tr>
                      <th className="px-4 py-3">
                        <SortableHeader
                          label="Person"
                          active={userSortBy === "display_name"}
                          direction={userSortDir}
                          onClick={() => toggleUserSort("display_name")}
                        />
                      </th>
                      <th className="px-4 py-3 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                        Identity Key (Immutable)
                      </th>
                      <th className="px-4 py-3 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                        Roles &amp; Scope
                      </th>
                      <th className="px-4 py-3">
                        <SortableHeader
                          label="Status"
                          active={userSortBy === "account_status"}
                          direction={userSortDir}
                          onClick={() => toggleUserSort("account_status")}
                        />
                      </th>
                      <th className="px-4 py-3">
                        <SortableHeader
                          label="Created"
                          active={userSortBy === "created_at"}
                          direction={userSortDir}
                          onClick={() => toggleUserSort("created_at")}
                        />
                      </th>
                      <th className="px-4 py-3 text-right text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                        Actions
                      </th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {usersQuery.data.items.map((u) => {
                      const isSelf = u.user_id === principal?.user_id;
                      return (
                        <tr key={u.user_id} className="transition-colors hover:bg-slate-50/70">
                          <td className="px-4 py-3">
                            <div className="flex items-center gap-2">
                              <button
                                type="button"
                                onClick={() => setSelectedUserId(u.user_id)}
                                className="text-left font-semibold text-slate-900 hover:text-indigo-700 hover:underline"
                              >
                                {u.display_name}
                              </button>
                              {isSelf && (
                                <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-semibold text-slate-600">
                                  You
                                </span>
                              )}
                            </div>
                            <p className="mt-0.5 text-xs text-slate-500">{u.email || "—"}</p>
                          </td>
                          <td className="px-4 py-3">
                            <p className="text-xs font-medium text-slate-700">
                              {u.identity_provider}
                            </p>
                            {u.identity_linked ? (
                              <p
                                className="mt-0.5 max-w-[190px] truncate font-mono text-[11px] text-slate-500"
                                title={maskEntraIdForDisplay(u.external_subject_id)}
                              >
                                {maskEntraIdForDisplay(u.external_subject_id)}
                              </p>
                            ) : (
                              <SemanticBadge tone="warning" className="mt-0.5">
                                Awaiting Entra Redemption
                              </SemanticBadge>
                            )}
                          </td>
                          <td className="px-4 py-3">
                            <div className="flex flex-wrap gap-1">
                              {u.roles.length === 0 ? (
                                <span className="text-xs text-slate-400">No active role</span>
                              ) : (
                                u.roles.map((r) => (
                                  <SemanticBadge key={r} showDot={false}>
                                    {r}
                                  </SemanticBadge>
                                ))
                              )}
                            </div>
                            {(u.hospital_count ?? 0) > 0 && (
                              <p className="mt-1 text-[11px] text-slate-500">
                                {formatNumber(u.hospital_count)}{" "}
                                {u.hospital_count === 1 ? "hospital" : "hospitals"}
                              </p>
                            )}
                          </td>
                          <td className="px-4 py-3">
                            <SemanticBadge tone={accountStatusTone(u.account_status)}>
                              {u.account_status}
                            </SemanticBadge>
                          </td>
                          <td className="whitespace-nowrap px-4 py-3 text-xs tabular-nums text-slate-500">
                            {formatDateTime(u.created_at)}
                          </td>
                          <td className="whitespace-nowrap px-4 py-3 text-right">
                            <div className="inline-flex items-center gap-1">
                              <button
                                type="button"
                                onClick={() => setSelectedUserId(u.user_id)}
                                className="rounded-md px-2 py-1 text-xs font-semibold text-indigo-700 hover:bg-indigo-50"
                              >
                                Inspect
                              </button>
                              {!isSelf && !u.roles.includes("SuperAdmin") && !u.identity_linked && (
                                <>
                                  {u.primary_membership_id ? (
                                    <button
                                      type="button"
                                      disabled={resendMutation.isPending}
                                      onClick={() =>
                                        resendMutation.mutate(u.primary_membership_id!)
                                      }
                                      className="rounded-md px-2 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100 disabled:opacity-45"
                                    >
                                      {resendMutation.isPending &&
                                      resendMutation.variables === u.primary_membership_id
                                        ? "Submitting..."
                                        : "Resend"}
                                    </button>
                                  ) : null}
                                  <button
                                    type="button"
                                    onClick={() => {
                                      deletePendingMutation.reset();
                                      deleteOrphanMutation.reset();
                                      setDeletePendingReason("");
                                      setDeletePendingEntra(false);
                                      if (u.primary_membership_id) {
                                        setDeletePendingTarget({
                                          membership_id: u.primary_membership_id,
                                          hospital_id: 0,
                                          hospital_code: "",
                                          hospital_name: "",
                                          user_id: u.user_id,
                                          email: u.email,
                                          display_name: u.display_name,
                                          account_status: u.account_status,
                                          invitation_status: "PendingInvitation",
                                          identity_linked: false,
                                          is_active: false,
                                          created_at: u.created_at,
                                        });
                                      } else {
                                        setDeleteOrphanTarget(u);
                                      }
                                    }}
                                    className="rounded-md px-2 py-1 text-xs font-medium text-rose-700 hover:bg-rose-50"
                                  >
                                    Delete User
                                  </button>
                                </>
                              )}
                              {!isSelf &&
                                !u.roles.includes("SuperAdmin") &&
                                u.identity_linked &&
                                u.account_status === "Active" && (
                                <>
                                  <button
                                    type="button"
                                    onClick={() => setUserConfirm({ user: u, action: "suspend" })}
                                    className="rounded-md px-2 py-1 text-xs font-medium text-amber-700 hover:bg-amber-50"
                                  >
                                    Suspend
                                  </button>
                                  <button
                                    type="button"
                                    onClick={() =>
                                      setUserConfirm({ user: u, action: "deprovision" })
                                    }
                                    className="rounded-md px-2 py-1 text-xs font-medium text-rose-700 hover:bg-rose-50"
                                  >
                                    Deprovision
                                  </button>
                                </>
                              )}
                              {!isSelf &&
                                !u.roles.includes("SuperAdmin") &&
                                u.identity_linked &&
                                (u.account_status === "Suspended" ||
                                  u.account_status === "Disabled") && (
                                  <>
                                    <button
                                      type="button"
                                      onClick={() =>
                                        setUserConfirm({ user: u, action: "reactivate" })
                                      }
                                      className="rounded-md px-2 py-1 text-xs font-semibold text-emerald-700 hover:bg-emerald-50"
                                    >
                                      Reactivate
                                    </button>
                                    <button
                                      type="button"
                                      onClick={() =>
                                        setUserConfirm({ user: u, action: "deprovision" })
                                      }
                                      className="rounded-md px-2 py-1 text-xs font-medium text-rose-700 hover:bg-rose-50"
                                    >
                                      Deprovision
                                    </button>
                                  </>
                                )}
                              {!isSelf &&
                                u.identity_linked &&
                                u.account_status === "Deprovisioned" && (
                                  <button
                                    type="button"
                                    onClick={() => {
                                      setSelectedUserId(u.user_id);
                                      setRestoreReason("");
                                      setRestoreMembershipIds([]);
                                      setRestoreTarget(u);
                                    }}
                                    className="rounded-md px-2 py-1 text-xs font-semibold text-teal-700 hover:bg-teal-50"
                                  >
                                    Restore
                                  </button>
                                )}
                            </div>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
              <PaginationBar
                page={usersQuery.data.page}
                totalPages={usersQuery.data.total_pages}
                total={usersQuery.data.total}
                pageSize={usersQuery.data.page_size}
                onPageChange={setUserPage}
              />
            </div>
          )}
        </div>
      )}

      {/* TAB 2: HOSPITAL ADMINISTRATORS & ONBOARDING */}
      {activeTab === "admins" && (
        <div className="mc-tab-enter space-y-4">
          <FilterBar
            searchValue={adminSearch}
            onSearchChange={(val) => {
              setAdminSearch(val);
              setAdminPage(1);
            }}
            searchLabel="Search hospital administrators"
            searchPlaceholder="Search by administrator name, email, or hospital..."
            hasActiveFilters={hasAdminFilters}
            onReset={() => {
              setAdminSearch("");
              setAdminHospitalFilter("");
              setInvitationFilter("");
              setAdminPage(1);
            }}
          >
            <select
              aria-label="Filter administrators by hospital"
              value={adminHospitalFilter}
              onChange={(e) => {
                setAdminHospitalFilter(e.target.value);
                setAdminPage(1);
              }}
              className="rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700"
            >
              <option value="">All hospitals</option>
              {hospitals.map((h) => (
                <option key={h.hospital_id} value={String(h.hospital_id)}>
                  {h.hospital_name}
                </option>
              ))}
            </select>
            <select
              aria-label="Filter by onboarding status"
              value={invitationFilter}
              onChange={(e) => {
                setInvitationFilter(e.target.value);
                setAdminPage(1);
              }}
              className="rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700"
            >
              <option value="">All onboarding states</option>
              <option value="Active">Membership Active</option>
              <option value="PendingInvitation">Pending / Failed Invitation</option>
              <option value="Suspended">Suspended / Revoked</option>
            </select>
          </FilterBar>

          {adminsQuery.isLoading ? (
            <TableSkeleton rows={6} cols={5} />
          ) : adminsQuery.isError ? (
            <ErrorState
              title="Unable to load HospitalAdmin memberships"
              description={extractPlatformError(
                adminsQuery.error,
                "Failed to load administrator memberships.",
              )}
              onRetry={() => void adminsQuery.refetch()}
            />
          ) : !adminsQuery.data || adminsQuery.data.items.length === 0 ? (
            <EmptyState
              icon="userCheck"
              title="No HospitalAdmin memberships found"
              description="Invite a Hospital Administrator to assign hospital-scoped governance access."
              action={
                <button
                  type="button"
                  onClick={() => {
                    inviteMutation.reset();
                    setInviteOpen(true);
                  }}
                  className="inline-flex items-center gap-1.5 rounded-md bg-indigo-700 px-3.5 py-2 text-xs font-semibold text-white hover:bg-indigo-800"
                >
                  <AdminIcon name="plus" className="h-3.5 w-3.5" />
                  Invite HospitalAdmin
                </button>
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
                          label="Administrator"
                          active={adminSortBy === "display_name"}
                          direction={adminSortDir}
                          onClick={() => toggleAdminSort("display_name")}
                        />
                      </th>
                      <th className="px-4 py-3">
                        <SortableHeader
                          label="Hospital Scope"
                          active={adminSortBy === "hospital_name"}
                          direction={adminSortDir}
                          onClick={() => toggleAdminSort("hospital_name")}
                        />
                      </th>
                      <th className="px-4 py-3 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                        Lifecycle &amp; Membership
                      </th>
                      <th className="px-4 py-3 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                        Entra &amp; Email Status
                      </th>
                      <th className="px-4 py-3 text-right text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                        Actions
                      </th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {adminsQuery.data.items.map((m) => {
                      const stage = deriveLifecycleStage(m);
                      const entraState = deriveEntraStatus(m);
                      const emailState = deriveEmailDeliveryState(m);
                      const redemptionState = deriveRedemptionState(m);
                      const tenantBlocked = isTenantBlockedItem(m);
                      const invRecordStatus = m.invitation_record_status ?? null;
                      const isUnredeemedPending =
                        !m.identity_linked &&
                        invRecordStatus !== "Revoked" &&
                        invRecordStatus !== "Expired" &&
                        m.invitation_status !== "Revoked" &&
                        m.invitation_status !== "Expired";
                      const isUnredeemedRevokedOrExpired =
                        !m.identity_linked &&
                        (invRecordStatus === "Revoked" ||
                          invRecordStatus === "Expired" ||
                          m.invitation_status === "Revoked" ||
                          m.invitation_status === "Expired");
                      const canResubmitEntra =
                        isUnredeemedPending && (m.can_resubmit_entra ?? !m.graph_invitation_id);
                      const canResendBrandedEmail =
                        isUnredeemedPending &&
                        Boolean(m.graph_invitation_id) &&
                        Boolean(m.can_resend_branded_email);
                      const canManageMembership =
                        m.identity_linked && m.account_status === "Active";
                      return (
                        <tr key={m.membership_id} className="transition-colors hover:bg-slate-50/70">
                          <td className="px-4 py-3">
                            <button
                              type="button"
                              onClick={() => setSelectedUserId(m.user_id)}
                              className="text-left font-semibold text-slate-900 hover:text-indigo-700 hover:underline"
                            >
                              {m.display_name}
                            </button>
                            <p className="mt-0.5 text-xs text-slate-500">{m.email}</p>
                          </td>
                          <td className="px-4 py-3">
                            <Link
                              to={`/platform/hospitals/${m.hospital_id}`}
                              className="font-medium text-slate-900 hover:text-indigo-700 hover:underline"
                            >
                              {m.hospital_name}
                            </Link>
                            <p className="font-mono text-[11px] text-slate-500">
                              {m.hospital_code} · HospitalAdmin
                            </p>
                          </td>
                          <td className="px-4 py-3">
                            <div className="flex flex-wrap items-center gap-1.5">
                              <SemanticBadge tone={lifecycleBadgeTone(stage)}>
                                {stage}
                              </SemanticBadge>
                              <SemanticBadge tone={accountStatusTone(m.account_status)} showDot={false}>
                                Account: {m.account_status}
                              </SemanticBadge>
                              <SemanticBadge
                                tone={m.is_active ? "success" : "neutral"}
                                showDot={false}
                              >
                                Membership: {m.is_active ? "Active" : "Inactive"}
                              </SemanticBadge>
                            </div>
                            <p className="mt-1 text-[11px] text-slate-500">
                              Redemption: <span className="font-medium text-slate-700">{redemptionStateLabel(redemptionState)}</span>
                              {m.invited_user_entra_oid_masked
                                ? ` · OID: ${m.invited_user_entra_oid_masked}`
                                : ""}
                            </p>
                          </td>
                          <td className="px-4 py-3">
                            <div className="flex flex-wrap items-center gap-1.5">
                              <SemanticBadge tone={entraStatusTone(entraState)}>
                                {entraStatusLabel(entraState)}
                              </SemanticBadge>
                              <SemanticBadge tone={emailDeliveryStateTone(emailState)} showDot={false}>
                                Email: {emailDeliveryStateLabel(emailState)}
                              </SemanticBadge>
                            </div>
                            {tenantBlocked ? (
                              <p className="mt-1 max-w-xs text-[11px] font-medium text-rose-700">
                                {TENANT_BLOCKED_UI_MESSAGE}
                              </p>
                            ) : (m.email_delivery_detail || m.delivery_detail) ? (
                              <p
                                className={`mt-1 max-w-xs truncate text-[11px] ${
                                  m.delivery_status === "delivery_failed" ||
                                  emailState === "Failed"
                                    ? "font-medium text-rose-700"
                                    : "text-slate-500"
                                }`}
                                title={m.email_delivery_detail || m.delivery_detail || undefined}
                              >
                                {m.email_delivery_detail || m.delivery_detail}
                              </p>
                            ) : null}
                          </td>
                          <td className="whitespace-nowrap px-4 py-3 text-right">
                            <div className="inline-flex flex-wrap items-center justify-end gap-1">
                              <button
                                type="button"
                                onClick={() => setSelectedUserId(m.user_id)}
                                className="rounded-md px-2 py-1 text-xs font-semibold text-indigo-700 hover:bg-indigo-50"
                              >
                                Inspect
                              </button>
                              {canResubmitEntra && (
                                <button
                                  type="button"
                                  disabled={resendMutation.isPending}
                                  onClick={() => resendMutation.mutate(m.membership_id)}
                                  className="rounded-md px-2 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100 disabled:opacity-45"
                                >
                                  {resendMutation.isPending &&
                                  resendMutation.variables === m.membership_id
                                    ? "Submitting..."
                                    : "Resubmit to Entra"}
                                </button>
                              )}
                              {canResendBrandedEmail && (
                                <button
                                  type="button"
                                  disabled={resendBrandedEmailMutation.isPending}
                                  onClick={() => resendBrandedEmailMutation.mutate(m.membership_id)}
                                  className="rounded-md px-2 py-1 text-xs font-medium text-teal-700 hover:bg-teal-50 disabled:opacity-45"
                                >
                                  {resendBrandedEmailMutation.isPending &&
                                  resendBrandedEmailMutation.variables === m.membership_id
                                    ? "Sending..."
                                    : "Resend Branded Email"}
                                </button>
                              )}
                              {isUnredeemedPending && (
                                <button
                                  type="button"
                                  onClick={() =>
                                    setAdminConfirm({ membership: m, action: "revoke" })
                                  }
                                  className="rounded-md px-2 py-1 text-xs font-medium text-rose-700 hover:bg-rose-50"
                                >
                                  Revoke Invitation
                                </button>
                              )}
                              {isUnredeemedRevokedOrExpired && (
                                <button
                                  type="button"
                                  disabled={createNewInviteMutation.isPending}
                                  onClick={() => createNewInviteMutation.mutate(m.membership_id)}
                                  className="rounded-md px-2 py-1 text-xs font-semibold text-indigo-700 hover:bg-indigo-50 disabled:opacity-45"
                                >
                                  Create New Invitation
                                </button>
                              )}
                              {!m.identity_linked && (
                                <button
                                  type="button"
                                  onClick={() => {
                                    setDeletePendingReason("");
                                    setDeletePendingEntra(false);
                                    setDeletePendingTarget(m);
                                  }}
                                  className="rounded-md px-2 py-1 text-xs font-medium text-rose-700 hover:bg-rose-50"
                                >
                                  Delete User
                                </button>
                              )}
                              {canManageMembership && (
                                <button
                                  type="button"
                                  onClick={() =>
                                    setAdminConfirm({
                                      membership: m,
                                      action: m.is_active ? "deactivate" : "activate",
                                    })
                                  }
                                  className={`rounded-md px-2 py-1 text-xs font-medium ${
                                    m.is_active
                                      ? "text-amber-700 hover:bg-amber-50"
                                      : "text-emerald-700 hover:bg-emerald-50"
                                  }`}
                                >
                                  {m.is_active ? "Remove Hospital Access" : "Activate Membership"}
                                </button>
                              )}
                            </div>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
              <PaginationBar
                page={adminsQuery.data.page}
                totalPages={adminsQuery.data.total_pages}
                total={adminsQuery.data.total}
                pageSize={adminsQuery.data.page_size}
                onPageChange={setAdminPage}
              />
            </div>
          )}
        </div>
      )}

      {/* User & Invitation Details Drawer */}
      <DetailDrawer
        open={selectedUserId !== null}
        title={detail?.display_name ?? `User #${selectedUserId}`}
        subtitle={detail?.email || undefined}
        badge={
          detail ? (
            <SemanticBadge tone={accountStatusTone(detail.account_status)}>
              Account: {detail.account_status}
            </SemanticBadge>
          ) : undefined
        }
        onClose={() => setSelectedUserId(null)}
        width="xl"
      >
        {detailQuery.isLoading ? (
          <TableSkeleton rows={4} cols={2} />
        ) : detailQuery.isError ? (
          <ErrorState
            title="Unable to load user profile"
            description={extractPlatformError(detailQuery.error, "Failed to load user details.")}
            onRetry={() => void detailQuery.refetch()}
          />
        ) : detail ? (
          <div className="space-y-5">
            {/* Verified Status Banner for HospitalAdmin Invitation / Account */}
            {primaryBanner && (
              <div
                role="status"
                className={`rounded-lg border px-4 py-3 text-xs ${
                  primaryBanner.tone === "danger"
                    ? "border-rose-200 bg-rose-50 text-rose-900"
                    : primaryBanner.tone === "warning"
                      ? "border-amber-200 bg-amber-50 text-amber-950"
                      : primaryBanner.tone === "success"
                        ? "border-emerald-200 bg-emerald-50 text-emerald-950"
                        : "border-sky-200 bg-sky-50 text-sky-950"
                }`}
              >
                <p className="font-semibold">{primaryBanner.title}</p>
                <p className="mt-1 leading-relaxed">{primaryBanner.body}</p>
              </div>
            )}

            {/* SECTION 1: Independent Lifecycle Summary (Account, Identity, Invitation, Membership) */}
            <section className="rounded-lg border border-slate-200 bg-slate-50/70 p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-600">
                  Identity &amp; Invitation
                </h4>
                <SemanticBadge tone={detail.identity_linked ? "success" : "warning"}>
                  {detail.identity_linked ? "Verified Entra Identity" : "Awaiting Entra Verification"}
                </SemanticBadge>
              </div>
              <dl className="mt-3 grid grid-cols-1 gap-3 text-xs sm:grid-cols-2">
                <div>
                  <dt className="text-slate-500">Account Status</dt>
                  <dd className="mt-1">
                    <SemanticBadge tone={accountStatusTone(detail.account_status)}>
                      {detail.account_status}
                    </SemanticBadge>
                  </dd>
                </div>
                <div>
                  <dt className="text-slate-500">Entra Identity Status</dt>
                  <dd className="mt-0.5 font-semibold text-slate-900">
                    {detail.identity_linked ? "Verified (Immutable OID Linked)" : "Pending Verification"}
                  </dd>
                </div>
                <div>
                  <dt className="text-slate-500">Latest Invitation Status</dt>
                  <dd className="mt-0.5 font-semibold text-slate-900">
                    {primaryInvitation?.invitation_record_status ??
                      (primaryInvitation ? primaryInvitation.invitation_status : "No invitation record")}
                  </dd>
                </div>
                <div>
                  <dt className="text-slate-500">Hospital Membership Status</dt>
                  <dd className="mt-0.5 font-semibold text-slate-900">
                    {primaryInvitation
                      ? primaryInvitation.membership_status ??
                        (primaryInvitation.is_active ? "Active" : "Inactive")
                      : (detail.all_memberships ?? []).some((m) => m.is_active)
                        ? "Active"
                        : "None / Inactive"}
                  </dd>
                </div>
                <div>
                  <dt className="text-slate-500">Recipient</dt>
                  <dd className="mt-0.5 font-semibold text-slate-900">{detail.display_name}</dd>
                  <dd className="text-[11px] text-slate-600">{detail.email || "—"}</dd>
                </div>
                <div>
                  <dt className="text-slate-500">Identity Provider</dt>
                  <dd className="mt-0.5 font-semibold text-slate-900">
                    {detail.identity_provider === "EntraID"
                      ? "Microsoft Entra ID (Workforce / B2B)"
                      : detail.identity_provider}
                  </dd>
                </div>
                <div>
                  <dt className="text-slate-500">Entra Guest Object ID (Masked)</dt>
                  <dd className="mt-0.5 break-all font-mono text-[11px] text-slate-800">
                    {primaryInvitation?.invited_user_entra_oid_masked ??
                      maskEntraIdForDisplay(detail.external_subject_id)}
                  </dd>
                </div>
                <div>
                  <dt className="text-slate-500">Created</dt>
                  <dd className="mt-0.5 tabular-nums text-slate-800">
                    {formatDateTime(detail.created_at)}
                  </dd>
                </div>
                <div className="col-span-2">
                  <dt className="text-slate-500">Microsoft Entra Directory State</dt>
                  <dd className="mt-1 flex flex-wrap items-center gap-2">
                    <button
                      type="button"
                      disabled={entraStatusQuery.isFetching}
                      onClick={() => void entraStatusQuery.refetch()}
                      className="rounded-md border border-slate-300 bg-white px-2.5 py-1 text-[11px] font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-50"
                    >
                      {entraStatusQuery.isFetching ? "Checking Entra..." : "Check Entra Status"}
                    </button>
                    {entraStatusQuery.data &&
                      entraStatusQuery.data.user_id === detail.user_id && (
                        <span className="text-[11px] font-medium text-slate-800">
                          Status: <strong>{entraStatusQuery.data.status}</strong>
                          {entraStatusQuery.data.required_permission
                            ? ` (Requires ${entraStatusQuery.data.required_permission})`
                            : ""}
                          {entraStatusQuery.data.detail ? ` — ${entraStatusQuery.data.detail}` : ""}
                        </span>
                      )}
                  </dd>
                </div>
              </dl>

              {!detail.identity_linked && (
                <p className="mt-3 rounded-md border border-slate-200 bg-white px-3 py-2 text-[11px] leading-relaxed text-slate-600">
                  Identity linking is automatic and immutable: MediConnect binds the Entra Object ID
                  returned by Microsoft Graph only after the invitee redeems the B2B invitation and
                  authenticates with verified MFA. Manual Object ID entry is disabled.
                </p>
              )}

              {!isSelfDetail &&
                !detail.roles.includes("SuperAdmin") &&
                !detail.identity_linked &&
                detail.memberships.length === 0 && (
                  <div className="mt-3 flex flex-wrap gap-2 border-t border-slate-200/80 pt-3">
                    <button
                      type="button"
                      onClick={() => {
                        deleteOrphanMutation.reset();
                        setDeletePendingReason("");
                        setDeletePendingEntra(false);
                        setDeleteOrphanTarget(detail);
                      }}
                      className="rounded-md border border-rose-300 bg-rose-50 px-3 py-1.5 text-xs font-semibold text-rose-800 hover:bg-rose-100"
                    >
                      Delete User
                    </button>
                  </div>
                )}

              {!isSelfDetail && detail.identity_linked && (
                <div className="mt-3 flex flex-wrap gap-2 border-t border-slate-200/80 pt-3">
                  {detail.account_status === "Active" && (
                    <>
                      <button
                        type="button"
                        onClick={() => setUserConfirm({ user: detail, action: "suspend" })}
                        className="rounded-md border border-amber-300 bg-amber-50 px-3 py-1.5 text-xs font-semibold text-amber-800 hover:bg-amber-100"
                      >
                        Suspend Account
                      </button>
                      <button
                        type="button"
                        onClick={() => setUserConfirm({ user: detail, action: "deprovision" })}
                        className="rounded-md bg-rose-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-rose-800"
                      >
                        Deprovision User
                      </button>
                    </>
                  )}
                  {(detail.account_status === "Suspended" ||
                    detail.account_status === "Disabled") && (
                    <>
                      <button
                        type="button"
                        onClick={() => setUserConfirm({ user: detail, action: "reactivate" })}
                        className="rounded-md bg-emerald-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-800"
                      >
                        Reactivate Account
                      </button>
                      <button
                        type="button"
                        onClick={() => setUserConfirm({ user: detail, action: "deprovision" })}
                        className="rounded-md border border-rose-300 bg-white px-3 py-1.5 text-xs font-semibold text-rose-700 hover:bg-rose-50"
                      >
                        Deprovision User
                      </button>
                    </>
                  )}
                  {detail.account_status === "Deprovisioned" && (
                    <button
                      type="button"
                      onClick={() => {
                        setRestoreReason("");
                        setRestoreMembershipIds([]);
                        setRestoreTarget(detail);
                      }}
                      className="rounded-md bg-teal-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-teal-800"
                    >
                      Restore Account
                    </button>
                  )}
                </div>
              )}
            </section>

            {/* SECTION 2: Delivery (Microsoft Graph B2B Invitations & Branded Email) */}
            {detail.memberships.length > 0 && (
              <section className="rounded-lg border border-slate-200 bg-white p-4">
                <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-600">
                  Delivery
                </h4>
                <div className="mt-3 space-y-4">
                  {detail.memberships.map((inv) => {
                    const entraState = deriveEntraStatus(inv);
                    const emailState = deriveEmailDeliveryState(inv);
                    const redemptionState = deriveRedemptionState(inv);
                    const tenantBlocked = isTenantBlockedItem(inv);
                    const invRecordStatus = inv.invitation_record_status ?? null;
                    const isUnredeemedPending =
                      !inv.identity_linked &&
                      invRecordStatus !== "Revoked" &&
                      invRecordStatus !== "Expired" &&
                      inv.invitation_status !== "Revoked" &&
                      inv.invitation_status !== "Expired";
                    const isUnredeemedRevokedOrExpired =
                      !inv.identity_linked &&
                      (invRecordStatus === "Revoked" ||
                        invRecordStatus === "Expired" ||
                        inv.invitation_status === "Revoked" ||
                        inv.invitation_status === "Expired");
                    const canResubmitEntra =
                      isUnredeemedPending && (inv.can_resubmit_entra ?? !inv.graph_invitation_id);
                    const canResendBrandedEmail =
                      isUnredeemedPending &&
                      Boolean(inv.graph_invitation_id) &&
                      Boolean(inv.can_resend_branded_email);
                    const canCheckRedemption =
                      !inv.identity_linked && Boolean(inv.graph_invitation_id);
                    const canManageMembership =
                      inv.identity_linked && detail.account_status === "Active";
                    const lastRedemptionCheck = redemptionChecks[inv.membership_id];
                    return (
                      <div
                        key={inv.membership_id}
                        className="rounded-lg border border-slate-200/80 bg-slate-50/50 p-3.5 text-xs"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="font-semibold text-slate-900">
                            {inv.hospital_name} ({inv.hospital_code})
                          </span>
                          <div className="flex flex-wrap items-center gap-1.5">
                            <SemanticBadge tone={entraStatusTone(entraState)}>
                              {entraStatusLabel(entraState)}
                            </SemanticBadge>
                            <SemanticBadge tone={emailDeliveryStateTone(emailState)} showDot={false}>
                              {emailDeliveryStateLabel(emailState)}
                            </SemanticBadge>
                          </div>
                        </div>

                        <dl className="mt-3 grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                          <div>
                            <dt className="text-slate-500">Entra Invitation Status</dt>
                            <dd className="mt-0.5 font-medium text-slate-900">
                              {entraStatusLabel(entraState)}
                            </dd>
                          </div>
                          <div>
                            <dt className="text-slate-500">Email Delivery Status</dt>
                            <dd className="mt-0.5 font-medium text-slate-900">
                              {emailDeliveryStateLabel(emailState)}
                              {inv.email_provider ? ` (${inv.email_provider})` : ""}
                            </dd>
                          </div>
                          <div>
                            <dt className="text-slate-500">Redemption Status</dt>
                            <dd className="mt-0.5 font-medium text-slate-900">
                              {redemptionStateLabel(redemptionState)}
                            </dd>
                          </div>
                          <div>
                            <dt className="text-slate-500">Hospital Membership Status</dt>
                            <dd className="mt-0.5 font-medium text-slate-900">
                              {inv.is_active ? "Active" : "Inactive"}
                            </dd>
                          </div>
                          <div>
                            <dt className="text-slate-500">Graph Invitation ID</dt>
                            <dd className="mt-0.5 break-all font-mono text-[11px] text-slate-700">
                              {inv.graph_invitation_id ?? "None (not created in Graph)"}
                            </dd>
                          </div>
                          <div>
                            <dt className="text-slate-500">Last Submitted / Attempts</dt>
                            <dd className="mt-0.5 tabular-nums text-slate-800">
                              {inv.last_sent_at
                                ? `${formatDateTime(inv.last_sent_at)} (${inv.send_count ?? 0} sent)`
                                : `Not yet submitted (${inv.send_count ?? 0} sent)`}
                            </dd>
                          </div>
                          {inv.email_provider_message_id && (
                            <div className="sm:col-span-2">
                              <dt className="text-slate-500">Email Provider Message ID</dt>
                              <dd className="mt-0.5 break-all font-mono text-[11px] text-slate-700">
                                {inv.email_provider_message_id}
                              </dd>
                            </div>
                          )}
                          {(inv.graph_request_id || inv.graph_correlation_id) && (
                            <div className="sm:col-span-2">
                              <dt className="text-slate-500">Graph Diagnostic IDs</dt>
                              <dd className="mt-0.5 break-all font-mono text-[11px] text-slate-700">
                                {inv.graph_request_id ? `request-id: ${inv.graph_request_id}` : ""}
                                {inv.graph_request_id && inv.graph_correlation_id ? " · " : ""}
                                {inv.graph_correlation_id
                                  ? `correlation-id: ${inv.graph_correlation_id}`
                                  : ""}
                                {inv.graph_error_code ? ` · code: ${inv.graph_error_code}` : ""}
                              </dd>
                            </div>
                          )}
                        </dl>

                        {lastRedemptionCheck && (
                          <div className="mt-3 rounded-md border border-sky-200 bg-sky-50/80 p-2.5 text-[11px] text-sky-950">
                            <p className="font-semibold">Live Redemption Check</p>
                            <p className="mt-0.5">
                              Directory status: <strong>{lastRedemptionCheck.directory_status}</strong>
                              {lastRedemptionCheck.detail ? ` — ${lastRedemptionCheck.detail}` : ""}
                            </p>
                          </div>
                        )}

                        {tenantBlocked && (
                          <div className="mt-3 rounded-md border border-rose-300 bg-rose-50 p-3 text-[11px] text-rose-950">
                            <p className="font-semibold">
                              Directory-Wide Microsoft Entra Security Restriction
                            </p>
                            <p className="mt-1 leading-relaxed">{TENANT_BLOCKED_UI_MESSAGE}</p>
                            {inv.failure_guidance &&
                              inv.failure_guidance.trim() !== TENANT_BLOCKED_UI_MESSAGE && (
                                <p className="mt-1.5 text-rose-900">{inv.failure_guidance}</p>
                              )}
                            <p className="mt-1.5 leading-relaxed text-rose-900">
                              Resubmitting will continue returning Microsoft Graph HTTP 403 until a
                              tenant Global Administrator opens a Microsoft Support ticket to lift
                              the directory-wide anti-abuse hold
                              {inv.graph_request_id
                                ? ` (quote Graph Request ID: ${inv.graph_request_id}).`
                                : "."}
                            </p>
                            {circuitBreakerQuery.data &&
                              circuitBreakerQuery.data.state !== "CLOSED" && (
                                <div className="mt-2 flex flex-wrap items-center justify-between gap-2 border-t border-rose-200 pt-2">
                                  <span className="text-[11px] font-medium text-rose-950">
                                    Circuit Breaker: <strong>{circuitBreakerQuery.data.state}</strong>
                                    {circuitBreakerQuery.data.next_probe_at
                                      ? ` (next probe ${new Date(circuitBreakerQuery.data.next_probe_at).toLocaleString()})`
                                      : ""}
                                  </span>
                                  <button
                                    type="button"
                                    disabled={resetCircuitBreakerMutation.isPending}
                                    onClick={() => resetCircuitBreakerMutation.mutate()}
                                    className="rounded border border-rose-300 bg-white px-2.5 py-1 text-[11px] font-semibold text-rose-900 hover:bg-rose-100 disabled:opacity-50"
                                  >
                                    {resetCircuitBreakerMutation.isPending
                                      ? "Resetting..."
                                      : "Reset Local Circuit Breaker"}
                                  </button>
                                </div>
                              )}
                          </div>
                        )}

                        {!tenantBlocked && inv.delivery_status === "delivery_failed" && (
                          <div className="mt-3 rounded-md border border-rose-200 bg-rose-50/80 p-3 text-[11px] text-rose-900">
                            <p className="font-semibold">
                              {inv.graph_invitation_id
                                ? "Invitation created — email delivery failed"
                                : "Failure Reason"}
                            </p>
                            <p className="mt-0.5">
                              {inv.email_delivery_detail ||
                                inv.delivery_detail ||
                                "Microsoft Graph rejected the invitation."}
                            </p>
                            {inv.failure_guidance && (
                              <>
                                <p className="mt-2 font-semibold text-rose-950">
                                  Recovery Guidance
                                </p>
                                <p className="mt-0.5 leading-relaxed">{inv.failure_guidance}</p>
                              </>
                            )}
                          </div>
                        )}

                        {inv.delivery_status === "not_configured" && inv.failure_guidance && (
                          <div className="mt-3 rounded-md border border-amber-200 bg-amber-50/80 p-3 text-[11px] text-amber-950">
                            <p className="font-semibold">Configuration Required</p>
                            <p className="mt-0.5 leading-relaxed">{inv.failure_guidance}</p>
                          </div>
                        )}

                        {(isUnredeemedPending ||
                          isUnredeemedRevokedOrExpired ||
                          canManageMembership) && (
                          <div className="mt-3 flex flex-wrap gap-2 border-t border-slate-200/70 pt-3">
                            {canResubmitEntra && (
                              <button
                                type="button"
                                disabled={resendMutation.isPending}
                                onClick={() => resendMutation.mutate(inv.membership_id)}
                                className="inline-flex items-center gap-1.5 rounded-md bg-indigo-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-indigo-800 disabled:opacity-50"
                              >
                                <AdminIcon name="refresh" className="h-3.5 w-3.5" />
                                {resendMutation.isPending
                                  ? "Submitting to Entra..."
                                  : "Resubmit to Entra"}
                              </button>
                            )}
                            {canResendBrandedEmail && (
                              <button
                                type="button"
                                disabled={resendBrandedEmailMutation.isPending}
                                onClick={() =>
                                  resendBrandedEmailMutation.mutate(inv.membership_id)
                                }
                                className="inline-flex items-center gap-1.5 rounded-md bg-teal-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-teal-800 disabled:opacity-50"
                              >
                                <AdminIcon name="refresh" className="h-3.5 w-3.5" />
                                {resendBrandedEmailMutation.isPending
                                  ? "Sending Email..."
                                  : "Resend Branded Email"}
                              </button>
                            )}
                            {canCheckRedemption && (
                              <button
                                type="button"
                                disabled={checkRedemptionMutation.isPending}
                                onClick={() => checkRedemptionMutation.mutate(inv.membership_id)}
                                className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-50"
                              >
                                {checkRedemptionMutation.isPending
                                  ? "Checking..."
                                  : "Check Redemption Status"}
                              </button>
                            )}
                            {isUnredeemedPending && (
                              <button
                                type="button"
                                onClick={() =>
                                  setAdminConfirm({ membership: inv, action: "revoke" })
                                }
                                className="rounded-md border border-rose-200 bg-white px-3 py-1.5 text-xs font-semibold text-rose-700 hover:bg-rose-50"
                              >
                                Revoke Invitation
                              </button>
                            )}
                            {isUnredeemedRevokedOrExpired && (
                              <button
                                type="button"
                                disabled={createNewInviteMutation.isPending}
                                onClick={() => createNewInviteMutation.mutate(inv.membership_id)}
                                className="inline-flex items-center gap-1.5 rounded-md bg-indigo-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-indigo-800 disabled:opacity-50"
                              >
                                <AdminIcon name="plus" className="h-3.5 w-3.5" />
                                Create New Invitation
                              </button>
                            )}
                            {!inv.identity_linked && !detail.roles.includes("SuperAdmin") && (
                              <button
                                type="button"
                                onClick={() => {
                                  setDeletePendingReason("");
                                  setDeletePendingEntra(false);
                                  setDeletePendingTarget(inv);
                                }}
                                className="rounded-md border border-rose-300 bg-rose-50 px-3 py-1.5 text-xs font-semibold text-rose-800 hover:bg-rose-100"
                              >
                                Delete Pending User
                              </button>
                            )}
                            {canManageMembership && (
                              <button
                                type="button"
                                onClick={() =>
                                  setAdminConfirm({
                                    membership: inv,
                                    action: inv.is_active ? "deactivate" : "activate",
                                  })
                                }
                                className={`rounded-md px-3 py-1.5 text-xs font-semibold ${
                                  inv.is_active
                                    ? "border border-amber-300 bg-amber-50 text-amber-800 hover:bg-amber-100"
                                    : "bg-emerald-700 text-white hover:bg-emerald-800"
                                }`}
                              >
                                {inv.is_active
                                  ? "Remove Hospital Access"
                                  : "Activate Hospital Membership"}
                              </button>
                            )}
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
              </section>
            )}

            {/* SECTION 3: Assigned Access (Read-Only Canonical Roles & Hospital Memberships) */}
            <section className="rounded-lg border border-slate-200 bg-white p-4">
              <div className="flex items-center justify-between gap-2">
                <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-600">
                  Assigned Access
                </h4>
                <Link
                  to="/platform/roles"
                  onClick={() => setSelectedUserId(null)}
                  className="text-[11px] font-semibold text-indigo-700 hover:underline"
                >
                  Role Governance Policy
                </Link>
              </div>

              <div className="mt-3">
                <p className="text-[11px] font-medium text-slate-500">
                  Assigned Canonical Roles (Read-Only)
                </p>
                <div className="mt-1.5 flex flex-wrap gap-1.5">
                  {detail.roles.length === 0 ? (
                    <span className="text-xs text-slate-500">No active canonical roles.</span>
                  ) : (
                    detail.roles.map((role) => (
                      <SemanticBadge
                        key={role}
                        tone={
                          role === "SuperAdmin"
                            ? "indigo"
                            : role === "HospitalAdmin"
                              ? "info"
                              : "neutral"
                        }
                        showDot={false}
                      >
                        {role}
                      </SemanticBadge>
                    ))
                  )}
                </div>
                <p className="mt-2 text-[11px] text-slate-500">
                  HospitalAdmin invitations are fixed to the HospitalAdmin role. SuperAdmin access
                  cannot be granted from People &amp; Access or ordinary role controls.
                </p>
              </div>

              <div className="mt-4 border-t border-slate-100 pt-3">
                <p className="text-[11px] font-medium text-slate-500">
                  Hospital Memberships ({(detail.all_memberships ?? detail.memberships).length})
                </p>
                {(detail.all_memberships ?? []).length === 0 && detail.memberships.length === 0 ? (
                  <p className="mt-2 text-xs text-slate-500">No hospital memberships assigned.</p>
                ) : (
                  <ul className="mt-2 space-y-2">
                    {(detail.all_memberships ?? []).map((m) => (
                      <li
                        key={m.membership_id}
                        className="flex items-center justify-between gap-3 rounded-md border border-slate-100 bg-slate-50/70 px-3 py-2 text-xs"
                      >
                        <div>
                          <Link
                            to={`/platform/hospitals/${m.hospital_id}`}
                            onClick={() => setSelectedUserId(null)}
                            className="font-semibold text-slate-900 hover:text-indigo-700 hover:underline"
                          >
                            {m.hospital_name}
                          </Link>
                          <p className="text-[11px] text-slate-500">
                            {m.hospital_code} · Role: {m.role_name} (Fixed)
                          </p>
                        </div>
                        <SemanticBadge tone={m.is_active ? "success" : "warning"}>
                          {m.is_active ? "Membership Active" : "Inactive — Awaiting Verification"}
                        </SemanticBadge>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </section>

            {/* SECTION 4: Audit History */}
            <section className="rounded-lg border border-slate-200 bg-white p-4">
              <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-600">
                Audit History ({detail.audit_history.length})
              </h4>
              {detail.audit_history.length === 0 ? (
                <p className="mt-2 text-xs text-slate-500">
                  No audit events recorded for this user or invitation yet.
                </p>
              ) : (
                <ul className="mt-3 divide-y divide-slate-100">
                  {detail.audit_history.slice(0, 15).map((ev) => (
                    <li key={ev.audit_event_id} className="py-2.5 text-xs">
                      <div className="flex items-center justify-between gap-2">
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

      {/* Invite HospitalAdmin Modal */}
      <FormModal
        open={inviteOpen}
        title="Invite Hospital Administrator"
        description="Creates a HospitalAdmin onboarding invitation fixed to the selected hospital."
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
            if (inviteMutation.isPending) return;
            inviteMutation.mutate();
          }}
          className="space-y-4"
        >
          <div>
            <label htmlFor="people_inv_name" className="block text-xs font-semibold text-slate-700">
              Full Name <span className="text-rose-600">*</span>
            </label>
            <input
              id="people_inv_name"
              required
              minLength={2}
              value={inviteName}
              onChange={(e) => setInviteName(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label
              htmlFor="people_inv_email"
              className="block text-xs font-semibold text-slate-700"
            >
              Email Address <span className="text-rose-600">*</span>
            </label>
            <input
              id="people_inv_email"
              type="email"
              required
              placeholder="name@hospital.org or personal@gmail.com"
              value={inviteEmail}
              onChange={(e) => setInviteEmail(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
            />
            <p className="mt-1 text-[11px] text-slate-500">
              Normalized case-insensitively to prevent duplicate invitations or memberships.
            </p>
          </div>
          <div>
            <label htmlFor="people_inv_phone" className="block text-xs font-semibold text-slate-700">
              Phone Number (Optional)
            </label>
            <input
              id="people_inv_phone"
              type="tel"
              placeholder="+91 98765 43210"
              value={invitePhone}
              onChange={(e) => setInvitePhone(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label htmlFor="people_inv_auth" className="block text-xs font-semibold text-slate-700">
              Onboarding &amp; Sign-In Method
            </label>
            <select
              id="people_inv_auth"
              value={inviteAuthMethod}
              onChange={(e) =>
                setInviteAuthMethod(
                  e.target.value as "local_password_google" | "microsoft_graph_b2b",
                )
              }
              className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm"
            >
              <option value="local_password_google">
                MediConnect Password + Google OAuth (SMTP Activation)
              </option>
              <option value="microsoft_graph_b2b">
                Microsoft Entra B2B Guest Invitation (Optional)
              </option>
            </select>
          </div>
          <div>
            <label htmlFor="people_inv_hosp" className="block text-xs font-semibold text-slate-700">
              Hospital <span className="text-rose-600">*</span>
            </label>
            <select
              id="people_inv_hosp"
              required
              value={inviteHospitalId}
              onChange={(e) => setInviteHospitalId(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm"
            >
              <option value="">Select hospital...</option>
              {hospitals.map((h) => (
                <option key={h.hospital_id} value={h.hospital_id}>
                  {h.hospital_name} ({h.hospital_code})
                </option>
              ))}
            </select>
          </div>
          <div className="rounded-md border border-slate-200 bg-slate-50/80 p-3 text-xs text-slate-700">
            <div className="flex items-center justify-between gap-2">
              <span className="font-semibold text-slate-800">Assigned Role (Fixed)</span>
              <SemanticBadge tone="indigo" showDot={false}>
                HospitalAdmin
              </SemanticBadge>
            </div>
            <p className="mt-1.5 text-[11px] leading-relaxed text-slate-600">
              {inviteAuthMethod === "local_password_google"
                ? "MediConnect sends a single-use activation link via SMTP. The recipient sets their own Argon2id password and may also sign in with Google OAuth once activated."
                : "Microsoft Graph dispatches a B2B invitation email through Microsoft Entra ID. HospitalAdmin access activates after Entra redemption and MFA sign-in."}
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
              {inviteMutation.isPending ? "Submitting..." : "Send Invitation"}
            </button>
          </div>
        </form>
      </FormModal>

      {/* Account Lifecycle Confirm Dialog */}
      <ConfirmDialog
        open={userConfirm !== null}
        title={
          userConfirm?.action === "deprovision"
            ? `Deprovision ${userConfirm.user.display_name}`
            : userConfirm?.action === "suspend"
              ? `Suspend ${userConfirm.user.display_name}`
              : `Reactivate ${userConfirm?.user.display_name ?? ""}`
        }
        description={
          userConfirm
            ? userConfirm.action === "deprovision"
              ? `Controlled soft-deprovisioning for ${userConfirm.user.display_name} (${userConfirm.user.email}).`
              : `Confirm updating account status for ${userConfirm.user.display_name} (${userConfirm.user.email})?`
            : ""
        }
        consequence={
          userConfirm?.action === "deprovision"
            ? "Removes active MediConnect login, revokes active sessions, deactivates all hospital memberships, and revokes unredeemed invitations. Immutable Entra OID mapping, invitation history, clinical/business records, and audit history are strictly retained and never deleted. The Microsoft Entra guest account is not deleted."
            : userConfirm?.action === "suspend"
              ? "Blocks MediConnect sign-in and revokes active sessions immediately while retaining existing hospital memberships and audit history for compliance review."
              : "Restores Active login status for this verified Microsoft Entra identity."
        }
        tone={
          userConfirm?.action === "deprovision"
            ? "danger"
            : userConfirm?.action === "suspend"
              ? "warning"
              : "primary"
        }
        confirmLabel={
          userConfirm?.action === "deprovision"
            ? "Confirm Deprovision"
            : userConfirm?.action === "suspend"
              ? "Suspend Account"
              : "Reactivate Account"
        }
        reasonLabel={
          userConfirm &&
          (userConfirm.action === "deprovision" || userConfirm.action === "suspend")
            ? "Audit Reason (required)"
            : "Audit Reason (optional)"
        }
        reasonPlaceholder={
          userConfirm?.action === "deprovision"
            ? "e.g., Offboarded from hospital administration"
            : userConfirm?.action === "suspend"
              ? "e.g., Temporary compliance hold"
              : "Optional audit note..."
        }
        requireReason={
          userConfirm?.action === "deprovision" || userConfirm?.action === "suspend"
        }
        pending={userLifecycleMutation.isPending}
        onCancel={() => {
          setUserConfirm(null);
          setDeprovisionEntra(false);
        }}
        onConfirm={(reason) => {
          if (!userConfirm) return;
          userLifecycleMutation.mutate({
            userId: userConfirm.user.user_id,
            action: userConfirm.action,
            reason,
            deleteFromEntra: userConfirm.action === "deprovision" ? deprovisionEntra : false,
          });
        }}
      >
        {userConfirm?.action === "deprovision" && (
          <label
            htmlFor="deprovision_entra_checkbox"
            className="flex items-start gap-2 rounded-md border border-slate-200 bg-slate-50 p-2.5 text-xs text-slate-700"
          >
            <input
              id="deprovision_entra_checkbox"
              name="deprovision_entra"
              type="checkbox"
              checked={deprovisionEntra}
              onChange={(e) => setDeprovisionEntra(e.target.checked)}
              className="mt-0.5 h-3.5 w-3.5 rounded border-slate-300 text-indigo-600"
            />
            <span>
              Also move the linked Microsoft Entra user to Entra recoverable deleted-users state
              (requires User.ReadWrite.All; never auto-purges permanently).
            </span>
          </label>
        )}
      </ConfirmDialog>

      {/* Delete Pending Never-Redeemed User & Invitation Modal */}
      <FormModal
        open={deletePendingTarget !== null}
        title={`Delete Pending User — ${deletePendingTarget?.display_name ?? ""}`}
        description="Permanently removes this never-redeemed pending user, hospital membership, and invitation from active lists while recording an audit tombstone. You can invite the same email again afterward."
        onClose={() => {
          deletePendingMutation.reset();
          setDeletePendingTarget(null);
        }}
      >
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (!deletePendingTarget || deletePendingReason.trim().length < 3) return;
            deletePendingMutation.mutate({
              membershipId: deletePendingTarget.membership_id,
              reason: deletePendingReason.trim(),
              deleteFromEntra: deletePendingEntra,
            });
          }}
          className="space-y-4"
        >
          <div className="rounded-md border border-rose-200 bg-rose-50 p-3 text-xs leading-relaxed text-rose-900">
            <p className="font-semibold">What will happen:</p>
            <ul className="mt-1 list-disc space-y-1 pl-4">
              <li>The invitation for {deletePendingTarget?.email} will be cancelled and removed.</li>
              <li>The pending hospital membership and unlinked pending account (if unused elsewhere) will be permanently deleted from active lists.</li>
              <li>Audit history is preserved, and you can invite {deletePendingTarget?.email} again immediately.</li>
            </ul>
          </div>
          <div>
            <label
              htmlFor="delete_pending_reason"
              className="block text-xs font-semibold text-slate-700"
            >
              Audit Reason <span className="text-rose-600">*</span>
            </label>
            <input
              id="delete_pending_reason"
              name="delete_pending_reason"
              type="text"
              required
              minLength={3}
              maxLength={250}
              value={deletePendingReason}
              onChange={(e) => setDeletePendingReason(e.target.value)}
              placeholder="e.g., Invited wrong email address or onboarding cancelled"
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
            />
          </div>
          <label
            htmlFor="delete_pending_entra"
            className="flex items-start gap-2 rounded-md border border-slate-200 bg-slate-50 p-2.5 text-xs text-slate-700"
          >
            <input
              id="delete_pending_entra"
              name="delete_pending_entra"
              type="checkbox"
              checked={deletePendingEntra}
              onChange={(e) => setDeletePendingEntra(e.target.checked)}
              className="mt-0.5 h-3.5 w-3.5 rounded border-slate-300 text-indigo-600"
            />
            <span>
              Also move the Microsoft Entra guest object (if created) to Entra recoverable
              deleted-users state (never auto-purges permanently; requires User.ReadWrite.All).
            </span>
          </label>
          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={() => {
                deletePendingMutation.reset();
                setDeletePendingTarget(null);
              }}
              className="rounded-md border border-slate-300 bg-white px-4 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={deletePendingMutation.isPending || deletePendingReason.trim().length < 3}
              className="rounded-md bg-rose-700 px-4 py-2 text-xs font-semibold text-white hover:bg-rose-800 disabled:opacity-50"
            >
              {deletePendingMutation.isPending ? "Deleting..." : "Delete Pending Invitation"}
            </button>
          </div>
        </form>
      </FormModal>

      {/* Delete Orphaned Pending Account Modal (0 memberships / 0 invitations) */}
      <FormModal
        open={deleteOrphanTarget !== null}
        title={`Delete User — ${deleteOrphanTarget?.display_name ?? ""}`}
        description="This account has not completed Entra verification and has no active hospital membership or invitation record. Deleting it will remove the unused pending MediConnect account. You can invite this email address again later."
        errorMessage={
          deleteOrphanMutation.isError
            ? extractPlatformError(deleteOrphanMutation.error, "Unable to delete pending user.")
            : null
        }
        onClose={() => {
          deleteOrphanMutation.reset();
          setDeleteOrphanTarget(null);
        }}
      >
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (!deleteOrphanTarget || deletePendingReason.trim().length < 3) return;
            deleteOrphanMutation.mutate({
              userId: deleteOrphanTarget.user_id,
              reason: deletePendingReason.trim(),
              deleteFromEntra: deletePendingEntra,
            });
          }}
          className="space-y-4"
        >
          <div className="rounded-md border border-rose-200 bg-rose-50 p-3 text-xs leading-relaxed text-rose-900">
            <p className="font-semibold">Account summary:</p>
            <ul className="mt-1 list-disc space-y-1 pl-4">
              <li>Email: {deleteOrphanTarget?.email}</li>
              <li>Status: {deleteOrphanTarget?.account_status} (no verified Entra linkage)</li>
              <li>
                An audit tombstone is preserved, and you can invite {deleteOrphanTarget?.email}{" "}
                again later.
              </li>
            </ul>
          </div>
          <div>
            <label
              htmlFor="delete_orphan_reason"
              className="block text-xs font-semibold text-slate-700"
            >
              Audit Reason <span className="text-rose-600">*</span>
            </label>
            <input
              id="delete_orphan_reason"
              name="delete_orphan_reason"
              type="text"
              required
              minLength={3}
              maxLength={250}
              value={deletePendingReason}
              onChange={(e) => setDeletePendingReason(e.target.value)}
              placeholder="e.g., Remove orphaned pending doctor account"
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
            />
          </div>
          <label
            htmlFor="delete_orphan_entra"
            className="flex items-start gap-2 rounded-md border border-slate-200 bg-slate-50 p-2.5 text-xs text-slate-700"
          >
            <input
              id="delete_orphan_entra"
              name="delete_orphan_entra"
              type="checkbox"
              checked={deletePendingEntra}
              onChange={(e) => setDeletePendingEntra(e.target.checked)}
              className="mt-0.5 h-3.5 w-3.5 rounded border-slate-300 text-indigo-600"
            />
            <span>
              Also move any matching Microsoft Entra guest object (if recorded) to Entra
              recoverable deleted-users state (never auto-purges permanently).
            </span>
          </label>
          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={() => {
                deleteOrphanMutation.reset();
                setDeleteOrphanTarget(null);
              }}
              className="rounded-md border border-slate-300 bg-white px-4 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={deleteOrphanMutation.isPending || deletePendingReason.trim().length < 3}
              className="rounded-md bg-rose-700 px-4 py-2 text-xs font-semibold text-white hover:bg-rose-800 disabled:opacity-50"
            >
              {deleteOrphanMutation.isPending ? "Deleting..." : "Delete User"}
            </button>
          </div>
        </form>
      </FormModal>

      {/* Restore Deprovisioned Account Modal (Explicit Membership Selection) */}
      <FormModal
        open={restoreTarget !== null}
        title={`Restore Account — ${restoreTarget?.display_name ?? ""}`}
        description="Reuses the existing immutable Microsoft Entra Object ID without creating a duplicate account. Select only the eligible hospital memberships you want to restore."
        errorMessage={
          restoreMutation.isError
            ? extractPlatformError(restoreMutation.error, "Unable to restore account.")
            : null
        }
        onClose={() => setRestoreTarget(null)}
      >
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (!restoreTarget) return;
            restoreMutation.mutate({
              userId: restoreTarget.user_id,
              reason: restoreReason.trim(),
              membershipIds: restoreMembershipIds,
            });
          }}
          className="space-y-4"
        >
          <div>
            <label
              htmlFor="restore_account_reason"
              className="block text-xs font-semibold text-slate-700"
            >
              Restoration Reason <span className="text-rose-600">*</span>
            </label>
            <input
              id="restore_account_reason"
              required
              minLength={3}
              maxLength={240}
              placeholder="e.g., Reassigned as HospitalAdmin for Apollo Medical Centre"
              value={restoreReason}
              onChange={(e) => setRestoreReason(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
            />
          </div>

          <div>
            <p className="text-xs font-semibold text-slate-700">
              Select Eligible Hospital Memberships to Restore (None selected automatically)
            </p>
            {(detail?.all_memberships ?? []).length === 0 ? (
              <p className="mt-1.5 text-xs text-slate-500">
                No previous hospital memberships found. Account will be restored to Active without
                hospital memberships.
              </p>
            ) : (
              <ul className="mt-2 space-y-2">
                {(detail?.all_memberships ?? []).map((m) => {
                  const eligible = m.hospital_status === "Active" && m.role_name !== "SuperAdmin";
                  const checked = restoreMembershipIds.includes(m.membership_id);
                  return (
                    <li
                      key={m.membership_id}
                      className="flex items-center justify-between gap-3 rounded-md border border-slate-200 bg-slate-50/70 px-3 py-2 text-xs"
                    >
                      <label className="flex cursor-pointer items-center gap-2.5">
                        <input
                          type="checkbox"
                          disabled={!eligible}
                          checked={checked}
                          onChange={(e) => {
                            if (e.target.checked) {
                              setRestoreMembershipIds((prev) => [...prev, m.membership_id]);
                            } else {
                              setRestoreMembershipIds((prev) =>
                                prev.filter((id) => id !== m.membership_id),
                              );
                            }
                          }}
                          className="h-4 w-4 rounded border-slate-300 text-teal-700"
                        />
                        <span>
                          <span className="font-semibold text-slate-900">{m.hospital_name}</span> (
                          {m.hospital_code}) · {m.role_name}
                        </span>
                      </label>
                      <SemanticBadge tone={eligible ? "info" : "warning"} showDot={false}>
                        {eligible ? "Eligible" : `Hospital ${m.hospital_status}`}
                      </SemanticBadge>
                    </li>
                  );
                })}
              </ul>
            )}
          </div>

          <div className="flex justify-end gap-2 border-t border-slate-100 pt-4">
            <button
              type="button"
              onClick={() => setRestoreTarget(null)}
              className="rounded-md border border-slate-300 px-4 py-2 text-xs font-semibold text-slate-700"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={restoreMutation.isPending || restoreReason.trim().length < 3}
              className="rounded-md bg-teal-700 px-4 py-2 text-xs font-semibold text-white hover:bg-teal-800 disabled:opacity-50"
            >
              {restoreMutation.isPending ? "Restoring..." : "Restore Account"}
            </button>
          </div>
        </form>
      </FormModal>

      {/* HospitalAdmin Membership / Invitation Confirm Dialog */}
      <ConfirmDialog
        open={adminConfirm !== null}
        title={
          adminConfirm?.action === "revoke"
            ? "Revoke Unredeemed Invitation"
            : adminConfirm?.action === "deactivate"
              ? "Remove Hospital Access"
              : "Activate Hospital Membership"
        }
        description={
          adminConfirm
            ? `${adminConfirm.membership.display_name} at ${adminConfirm.membership.hospital_name} (${adminConfirm.membership.hospital_code}).`
            : ""
        }
        consequence={
          adminConfirm?.action === "revoke"
            ? "Revokes this unredeemed invitation so the link can no longer be redeemed. Does not delete the user account or affect other hospital memberships."
            : adminConfirm?.action === "deactivate"
              ? "Removes HospitalAdmin access for this specific hospital only. Does not delete the global UserAccount, does not affect other hospital memberships, and preserves audit history."
              : "Activates HospitalAdmin access for this verified Entra identity at this hospital."
        }
        tone={
          adminConfirm?.action === "revoke"
            ? "danger"
            : adminConfirm?.action === "deactivate"
              ? "warning"
              : "primary"
        }
        confirmLabel={
          adminConfirm?.action === "revoke"
            ? "Revoke Invitation"
            : adminConfirm?.action === "deactivate"
              ? "Remove Hospital Access"
              : "Activate Membership"
        }
        reasonLabel={
          adminConfirm?.action === "deactivate" ? "Audit Reason (required)" : undefined
        }
        reasonPlaceholder={
          adminConfirm?.action === "deactivate"
            ? "e.g., Reassigned to another hospital"
            : undefined
        }
        requireReason={adminConfirm?.action === "deactivate"}
        pending={adminMembershipMutation.isPending}
        onCancel={() => setAdminConfirm(null)}
        onConfirm={(reason) => {
          if (!adminConfirm) return;
          adminMembershipMutation.mutate({
            membershipId: adminConfirm.membership.membership_id,
            action: adminConfirm.action,
            reason,
          });
        }}
      />
    </div>
  );
}
