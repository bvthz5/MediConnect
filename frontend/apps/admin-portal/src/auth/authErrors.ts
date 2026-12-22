/**
 * Typed Microsoft Entra ID / MSAL authentication error classifier & safe URL sanitizer.
 *
 * Strictly strips tokens, secrets, stack traces, and raw internal diagnostics so only
 * concise, actionable enterprise recovery guidance is shown to administrators.
 */

export interface EntraAuthErrorInfo {
  code: string;
  title: string;
  explanation: string;
  suggestedAction: string;
  isPermanentConfigError: boolean;
  allowRetry: boolean;
  allowSwitchAccount: boolean;
}

const TOKEN_LEAK_RE = /(eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]*)/g;

function extractSafeText(raw: unknown): string {
  if (!raw) return "";
  if (typeof raw === "string") return raw.replace(TOKEN_LEAK_RE, "[redacted]");
  if (raw instanceof Error) return (raw.message || raw.name).replace(TOKEN_LEAK_RE, "[redacted]");
  if (typeof raw === "object") {
    const rec = raw as Record<string, unknown>;
    const parts = [rec.errorCode, rec.code, rec.errorMessage, rec.message]
      .filter((p): p is string => typeof p === "string" && p.length > 0)
      .map((p) => p.replace(TOKEN_LEAK_RE, "[redacted]"));
    return parts.join(" ");
  }
  return "";
}

/**
 * Classifies Microsoft Entra / MSAL / network errors into safe, actionable UI states.
 */
export function classifyAuthError(rawError: unknown, explicitCode?: string | null): EntraAuthErrorInfo {
  const combined = `${explicitCode ?? ""} ${extractSafeText(rawError)}`.trim();
  const upper = combined.toUpperCase();
  const lower = combined.toLowerCase();

  if (upper.includes("AADSTS50011")) {
    return {
      code: "AADSTS50011",
      title: "Sign-in Redirect URI Mismatch",
      explanation:
        "The portal's redirect address does not match the Single-page application (SPA) redirect URIs registered in Microsoft Entra ID.",
      suggestedAction:
        "Confirm you are opening the configured portal URL (http://localhost:5175 in local development) and that the exact origin is registered in Entra App Registration → Authentication → SPA.",
      isPermanentConfigError: true,
      allowRetry: false,
      allowSwitchAccount: false,
    };
  }

  if (upper.includes("AADSTS500200")) {
    return {
      code: "AADSTS500200",
      title: "Personal Account Not Yet Redeemed",
      explanation:
        "Your personal Microsoft account cannot access the MediConnect organization application until the B2B guest invitation is redeemed.",
      suggestedAction:
        "Open your MediConnect invitation email, click Accept invitation, finish redeeming with Email One-Time Passcode or your Microsoft/Google identity, then sign in with Switch Account.",
      isPermanentConfigError: false,
      allowRetry: true,
      allowSwitchAccount: true,
    };
  }

  if (upper.includes("AADSTS50020")) {
    return {
      code: "AADSTS50020",
      title: "Account Not Found in Resource Tenant",
      explanation:
        "The selected Microsoft account does not exist as a member or invited guest in the MediConnect Entra directory.",
      suggestedAction:
        "Switch to your invited or organizational account, or ask a Platform SuperAdmin to verify your invitation in the MediConnect directory.",
      isPermanentConfigError: false,
      allowRetry: true,
      allowSwitchAccount: true,
    };
  }

  if (upper.includes("AADSTS700016")) {
    return {
      code: "AADSTS700016",
      title: "Application Not Found in Directory",
      explanation:
        "The configured Admin Portal client ID was not found in the target Microsoft Entra tenant.",
      suggestedAction:
        "Verify VITE_ENTRA_ADMIN_CLIENT_ID and VITE_ENTRA_STAFF_TENANT_ID match the MediConnect single-tenant app registration. Contact your platform administrator.",
      isPermanentConfigError: true,
      allowRetry: false,
      allowSwitchAccount: false,
    };
  }

  if (lower.includes("interaction_in_progress")) {
    return {
      code: "interaction_in_progress",
      title: "Sign-In Already in Progress",
      explanation:
        "A previous Microsoft authentication request is still finishing or was interrupted in this tab.",
      suggestedAction:
        "Wait a moment for the redirect to finish, or click Return to Login to reset the sign-in flow cleanly.",
      isPermanentConfigError: false,
      allowRetry: true,
      allowSwitchAccount: false,
    };
  }

  if (lower.includes("login_required")) {
    return {
      code: "login_required",
      title: "Session Sign-In Required",
      explanation: "Your Microsoft Entra session has expired or requires re-authentication.",
      suggestedAction: "Click Retry Sign-In or Switch Account to authenticate again with MFA.",
      isPermanentConfigError: false,
      allowRetry: true,
      allowSwitchAccount: true,
    };
  }

  if (
    upper.includes("AADSTS50076") ||
    upper.includes("AADSTS50079") ||
    upper.includes("AADSTS50074")
  ) {
    return {
      code: upper.includes("AADSTS50079") ? "AADSTS50079" : "AADSTS50076",
      title: "Multi-Factor Authentication Setup Required",
      explanation:
        "Your Microsoft Entra account requires MFA registration or additional verification before accessing MediConnect.",
      suggestedAction:
        "Click Retry Sign-In to complete Microsoft MFA setup, or register Microsoft Authenticator / a verification code at mysignins.microsoft.com/security-info.",
      isPermanentConfigError: false,
      allowRetry: true,
      allowSwitchAccount: true,
    };
  }

  if (
    lower.includes("user_cancelled") ||
    lower.includes("notallowederror") ||
    lower.includes("canceled") ||
    lower.includes("cancelled")
  ) {
    return {
      code: "user_cancelled",
      title: "Verification Prompt Cancelled",
      explanation:
        "The Microsoft sign-in or passkey prompt was cancelled before verification completed.",
      suggestedAction:
        "Click Retry Sign-In. If your device does not support passkeys, select \"Sign in another way\" on Microsoft's screen to use Microsoft Authenticator push (number matching) or a verification code.",
      isPermanentConfigError: false,
      allowRetry: true,
      allowSwitchAccount: true,
    };
  }

  if (lower.includes("consent_required") || lower.includes("interaction_required")) {
    return {
      code: "consent_required",
      title: "Administrator Consent or MFA Required",
      explanation:
        "Microsoft Entra requires additional consent or multi-factor verification before issuing an access token.",
      suggestedAction:
        "Click Retry Sign-In to complete verification, or contact your Entra tenant administrator to grant app consent.",
      isPermanentConfigError: false,
      allowRetry: true,
      allowSwitchAccount: true,
    };
  }

  if (
    lower.includes("failed to fetch") ||
    lower.includes("networkerror") ||
    lower.includes("network_error") ||
    lower.includes("network error") ||
    lower.includes("timed out") ||
    lower.includes("timeout") ||
    lower.includes("econnrefused") ||
    lower.includes("err_connection_refused")
  ) {
    return {
      code: "network_error",
      title: "Backend API Unreachable",
      explanation:
        "Unable to reach the MediConnect API backend. Your Microsoft Entra sign-in was not rejected by MFA; the API server is currently unreachable or not running.",
      suggestedAction:
        "Confirm the FastAPI backend is running and reachable, verify Azure SQL connectivity, then click Retry Verification.",
      isPermanentConfigError: false,
      allowRetry: true,
      allowSwitchAccount: false,
    };
  }

  return {
    code: explicitCode || "auth_error",
    title: "Authentication Could Not Complete",
    explanation:
      "Microsoft Entra sign-in was cancelled or could not be completed for this session.",
    suggestedAction: "Click Retry Sign-In or Switch Account to start a fresh authentication.",
    isPermanentConfigError: false,
    allowRetry: true,
    allowSwitchAccount: true,
  };
}

/**
 * Extracts Entra OAuth error parameters from either `?query` or `#hash` fragments.
 */
export function parseAuthErrorFromUrl(
  search: string,
  hash: string,
): EntraAuthErrorInfo | null {
  const queryParams = new URLSearchParams(search.startsWith("?") ? search.slice(1) : search);
  const hashClean = hash.startsWith("#") ? hash.slice(1) : hash;
  const hashParams = new URLSearchParams(hashClean);

  const errorCode = queryParams.get("error") || hashParams.get("error");
  const errorDesc =
    queryParams.get("error_description") || hashParams.get("error_description") || "";

  if (!errorCode && !errorDesc) {
    return null;
  }
  return classifyAuthError(errorDesc || errorCode, errorCode);
}

/**
 * Removes stale OAuth error parameters from the browser URL bar without reloading
 * so refreshing the page does not permanently preserve an old authentication error.
 */
export function clearAuthErrorParamsFromUrl(): void {
  if (typeof window === "undefined") {
    return;
  }
  const url = new URL(window.location.href);
  let changed = false;

  for (const key of ["error", "error_description", "error_subcode", "error_uri", "state"]) {
    if (url.searchParams.has(key)) {
      url.searchParams.delete(key);
      changed = true;
    }
  }

  if (url.hash && /(?:^|[#&])error=/.test(url.hash)) {
    url.hash = "";
    changed = true;
  }

  if (changed) {
    window.history.replaceState({}, document.title, `${url.pathname}${url.search}${url.hash}`);
  }
}
