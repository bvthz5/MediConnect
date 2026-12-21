import { useIsAuthenticated, useMsal } from "@azure/msal-react";
import { ApiRequestError } from "@mediconnect/api-client";
import type { HospitalAdminInvitationAcceptResponse } from "@mediconnect/shared-types";
import { useMutation } from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import {
  clearAuthErrorParamsFromUrl,
  parseAuthErrorFromUrl,
  type EntraAuthErrorInfo,
} from "../../auth/authErrors";
import { acquireAdminApiAccessToken, adminLoginRequest, adminMsalEnv } from "../../auth/msalConfig";
import { clearLoggedOutFlag } from "../../auth/sessionSecurity";
import { useAdminAuth } from "../../auth/useAdminAuth";
import { AdminIcon } from "../../components/AdminIcon";
import { adminApiClient } from "../../lib/api";

export function InvitationAcceptancePage() {
  const isMsalAuthenticated = useIsAuthenticated();
  const { instance } = useMsal();
  const { signedInUsername, retryVerification, switchAccount, signOut } = useAdminAuth();
  const [searchParams] = useSearchParams();
  const autoSubmittedRef = useRef(false);
  const [urlAuthError, setUrlAuthError] = useState<EntraAuthErrorInfo | null>(null);

  const invitationIdParam = searchParams.get("invitationId");
  const parsedInvitationId = useMemo(
    () =>
      invitationIdParam && /^\d+$/.test(invitationIdParam)
        ? Number(invitationIdParam)
        : undefined,
    [invitationIdParam],
  );

  // Capture any Entra redirect error once on arrival, then strip stale error params from URL
  // so refreshing does not permanently preserve the old error state.
  useEffect(() => {
    if (typeof window === "undefined") {
      return;
    }
    const parsed = parseAuthErrorFromUrl(window.location.search, window.location.hash);
    if (parsed) {
      setUrlAuthError(parsed);
      clearAuthErrorParamsFromUrl();
    }
  }, []);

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
            {urlAuthError && (
              <div
                role="alert"
                className="rounded-lg border border-amber-200 bg-amber-50 p-4 text-xs text-amber-950"
              >
                <p className="font-semibold">{urlAuthError.title}</p>
                <p className="mt-1 leading-relaxed">{urlAuthError.explanation}</p>
                <p className="mt-1.5 leading-relaxed text-amber-900">
                  <span className="font-semibold">Next step:</span> {urlAuthError.suggestedAction}
                </p>
                <div className="mt-3 flex flex-wrap gap-2">
                  {urlAuthError.allowRetry && (
                    <button
                      type="button"
                      onClick={() => {
                        setUrlAuthError(null);
                        clearLoggedOutFlag();
                        void instance.loginRedirect({
                          ...adminLoginRequest,
                          authority: adminMsalEnv.authority,
                        });
                      }}
                      className="rounded-md bg-amber-800 px-3 py-1.5 text-[11px] font-semibold text-white hover:bg-amber-900"
                    >
                      Retry Sign-In
                    </button>
                  )}
                  {urlAuthError.allowSwitchAccount && (
                    <button
                      type="button"
                      onClick={() => {
                        setUrlAuthError(null);
                        clearLoggedOutFlag();
                        void instance.loginRedirect({
                          ...adminLoginRequest,
                          authority: adminMsalEnv.authority,
                          prompt: "select_account",
                        });
                      }}
                      className="rounded-md border border-amber-300 bg-white px-3 py-1.5 text-[11px] font-semibold text-amber-900 hover:bg-amber-100/60"
                    >
                      Switch Account
                    </button>
                  )}
                  <Link
                    to="/login"
                    onClick={() => {
                      setUrlAuthError(null);
                      clearAuthErrorParamsFromUrl();
                    }}
                    className="rounded-md px-2.5 py-1.5 text-[11px] font-semibold text-amber-900 hover:bg-amber-100"
                  >
                    Return to Login
                  </Link>
                </div>
              </div>
            )}
            <p className="text-sm leading-relaxed text-slate-600">
              Sign in with the external account invited to the MediConnect Microsoft Entra tenant (
              <span className="font-mono text-xs text-slate-800">{adminMsalEnv.tenantId}</span>).
              MediConnect verifies your immutable Entra Object ID and MFA before activating hospital
              access.
            </p>
            <button
              type="button"
              onClick={() => {
                setUrlAuthError(null);
                clearLoggedOutFlag();
                void instance.loginRedirect({
                  ...adminLoginRequest,
                  authority: adminMsalEnv.authority,
                  prompt: "select_account",
                });
              }}
              className="w-full rounded-lg bg-indigo-700 px-4 py-2.5 text-sm font-semibold text-white hover:bg-indigo-800"
            >
              Sign in with Microsoft Entra ID
            </button>
            <p className="text-[11px] leading-relaxed text-slate-500">
              If prompted for a passkey on an unsupported device, select{" "}
              <strong className="text-slate-700">&ldquo;Sign in another way&rdquo;</strong> on
              Microsoft&apos;s screen to use Microsoft Authenticator (number matching) or a
              verification code. You can register MFA methods in{" "}
              <a
                href="https://mysignins.microsoft.com/security-info"
                target="_blank"
                rel="noopener noreferrer"
                className="font-semibold text-teal-700 underline underline-offset-2"
              >
                Microsoft Security Info
              </a>
              .
            </p>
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
              {signedInUsername && (
                <p className="mt-1.5 text-[11px] text-rose-700">
                  Signed in as <span className="font-mono font-semibold">{signedInUsername}</span>.
                  If this is not the invited account, switch Microsoft accounts below.
                </p>
              )}
            </div>
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={() => acceptMutation.mutate()}
                className="rounded-md bg-indigo-700 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-800"
              >
                Retry Verification
              </button>
              <button
                type="button"
                onClick={() => void switchAccount()}
                className="rounded-md border border-slate-300 bg-white px-4 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
              >
                Switch Account
              </button>
              <button
                type="button"
                onClick={() => void signOut()}
                className="rounded-md border border-rose-300 bg-white px-4 py-2 text-xs font-semibold text-rose-800 hover:bg-rose-50"
              >
                Sign Out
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
