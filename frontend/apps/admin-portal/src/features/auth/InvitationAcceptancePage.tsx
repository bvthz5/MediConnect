import { useIsAuthenticated, useMsal } from "@azure/msal-react";
import { ApiRequestError } from "@mediconnect/api-client";
import type { HospitalAdminInvitationAcceptResponse } from "@mediconnect/shared-types";
import { useMutation } from "@tanstack/react-query";
import { useEffect, useRef } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { acquireAdminApiAccessToken, adminLoginRequest } from "../../auth/msalConfig";
import { useAdminAuth } from "../../auth/useAdminAuth";
import { AdminIcon } from "../../components/AdminIcon";
import { adminApiClient } from "../../lib/api";

export function InvitationAcceptancePage() {
  const isMsalAuthenticated = useIsAuthenticated();
  const { instance } = useMsal();
  const { retryVerification } = useAdminAuth();
  const [searchParams] = useSearchParams();
  const autoSubmittedRef = useRef(false);

  const invitationIdParam = searchParams.get("invitationId");
  const parsedInvitationId =
    invitationIdParam && /^\d+$/.test(invitationIdParam) ? Number(invitationIdParam) : undefined;

  const acceptMutation = useMutation<HospitalAdminInvitationAcceptResponse, Error, void>({
    mutationFn: async () => {
      const token = await acquireAdminApiAccessToken();
      if (!token) {
        throw new Error("Waiting for Microsoft Entra access token.");
      }
      return adminApiClient.acceptHospitalAdminInvitation(parsedInvitationId);
    },
    onSuccess: () => {
      retryVerification();
    },
  });

  useEffect(() => {
    if (isMsalAuthenticated && !autoSubmittedRef.current && !acceptMutation.isSuccess) {
      autoSubmittedRef.current = true;
      acceptMutation.mutate();
    }
  }, [isMsalAuthenticated, acceptMutation]);

  const errorMessage =
    acceptMutation.error instanceof ApiRequestError
      ? acceptMutation.error.message
      : acceptMutation.error?.message;

  return (
    <div className="flex min-h-screen items-center justify-center bg-[#F5F7FB] px-4 py-12">
      <div className="w-full max-w-lg rounded-xl border border-slate-200 bg-white p-8 shadow-sm">
        <div className="flex items-center gap-3">
          <span className="inline-flex h-10 w-10 items-center justify-center rounded-lg bg-[#0B1528] text-teal-300">
            <AdminIcon name="shieldCheck" className="h-5 w-5" />
          </span>
          <div>
            <p className="text-[11px] font-semibold uppercase tracking-[0.12em] text-teal-700">
              Microsoft Entra ID Verification
            </p>
            <h1 className="text-lg font-semibold text-slate-900">
              Hospital Administrator Onboarding
            </h1>
          </div>
        </div>

        {!isMsalAuthenticated ? (
          <div className="mt-6 space-y-4">
            <p className="text-sm leading-relaxed text-slate-600">
              Sign in with the Microsoft Entra ID account you used to accept the invitation.
              MediConnect verifies your immutable Entra Object ID before activating hospital access.
            </p>
            <button
              type="button"
              onClick={() => void instance.loginRedirect(adminLoginRequest)}
              className="w-full rounded-lg bg-indigo-700 px-4 py-2.5 text-sm font-semibold text-white hover:bg-indigo-800"
            >
              Sign in with Microsoft Entra ID
            </button>
          </div>
        ) : acceptMutation.isPending ? (
          <div className="mt-6 rounded-lg border border-slate-200 bg-slate-50 p-4 text-sm text-slate-700">
            Verifying your Microsoft Entra identity and activating HospitalAdmin membership...
          </div>
        ) : acceptMutation.isError ? (
          <div className="mt-6 space-y-4">
            <div className="rounded-lg border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">
              <p className="font-semibold">Invitation verification failed</p>
              <p className="mt-1 text-xs">{errorMessage}</p>
            </div>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => acceptMutation.mutate()}
                className="rounded-md bg-indigo-700 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-800"
              >
                Retry Verification
              </button>
              <Link
                to="/login"
                className="rounded-md border border-slate-300 px-4 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
              >
                Return to Sign In
              </Link>
            </div>
          </div>
        ) : acceptMutation.isSuccess ? (
          <div className="mt-6 space-y-4">
            <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-900">
              <p className="font-semibold">HospitalAdmin Access Activated</p>
              <p className="mt-1 text-xs">
                Verified for <strong>{acceptMutation.data.hospital_name}</strong> (
                <span className="font-mono">{acceptMutation.data.hospital_code}</span>) as{" "}
                <strong>{acceptMutation.data.email}</strong>.
              </p>
            </div>
            <Link
              to="/hospital/dashboard"
              className="inline-flex w-full items-center justify-center rounded-lg bg-indigo-700 px-4 py-2.5 text-sm font-semibold text-white hover:bg-indigo-800"
            >
              Open Hospital Command Center
            </Link>
          </div>
        ) : null}
      </div>
    </div>
  );
}
