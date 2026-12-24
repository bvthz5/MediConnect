const HA_SESSION_KEY = "mediconnect_ha_session";
const HA_REMEMBER_EMAIL_KEY = "mediconnect_ha_remember_email";
const apiBaseUrl = import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000";

export interface HospitalAdminAuthLoginResponse {
  access_token: string;
  token_type: "bearer";
  expires_in: number;
  must_change_password: boolean;
  user_id: number;
  email: string;
  display_name: string;
  auth_method: "local_password" | "google_oauth";
}

export interface HospitalAdminActivationStatusResponse {
  status: "valid" | "expired" | "revoked" | "consumed" | "invalid";
  email_masked: string | null;
  hospital_name: string | null;
  admin_name: string | null;
  expires_at: string | null;
  detail: string;
}

export interface GoogleOAuthConfigResponse {
  enabled: boolean;
  provider: "google";
}

export function getHospitalAdminSessionToken(): string | null {
  if (typeof window === "undefined") {
    return null;
  }
  try {
    const raw = window.sessionStorage.getItem(HA_SESSION_KEY);
    return raw && raw.trim() ? raw.trim() : null;
  } catch {
    return null;
  }
}

export function setHospitalAdminSessionToken(token: string): void {
  if (typeof window === "undefined") {
    return;
  }
  try {
    window.sessionStorage.setItem(HA_SESSION_KEY, token);
  } catch {
    // Ignore storage errors.
  }
}

export function clearHospitalAdminSessionToken(): void {
  if (typeof window === "undefined") {
    return;
  }
  try {
    window.sessionStorage.removeItem(HA_SESSION_KEY);
  } catch {
    // Ignore storage errors.
  }
}

export function getRememberedAdminEmail(): string {
  if (typeof window === "undefined") {
    return "";
  }
  try {
    return window.localStorage.getItem(HA_REMEMBER_EMAIL_KEY) ?? "";
  } catch {
    return "";
  }
}

export function setRememberedAdminEmail(email: string, remember: boolean): void {
  if (typeof window === "undefined") {
    return;
  }
  try {
    if (remember && email.trim()) {
      window.localStorage.setItem(HA_REMEMBER_EMAIL_KEY, email.trim().toLowerCase());
    } else {
      window.localStorage.removeItem(HA_REMEMBER_EMAIL_KEY);
    }
  } catch {
    // Ignore storage errors.
  }
}

async function authFetch<T>(path: string, init?: RequestInit): Promise<T> {
  let resp: Response;
  try {
    resp = await fetch(`${apiBaseUrl}${path}`, {
      ...init,
      headers: {
        "Content-Type": "application/json",
        ...(init?.headers ?? {}),
      },
    });
  } catch {
    throw new Error(
      "We couldn't reach MediConnect right now. Please check your internet connection and try again in a moment.",
    );
  }
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok) {
    const serverMessage =
      typeof data?.message === "string" && data.message.trim()
        ? data.message.trim()
        : typeof data?.detail === "string" && data.detail.trim()
          ? data.detail.trim()
          : null;
    if (serverMessage) {
      throw new Error(serverMessage);
    }
    if (resp.status === 429) {
      throw new Error("Too many attempts right now. Please wait a minute and try again.");
    }
    if (resp.status === 503 || resp.status === 502 || resp.status === 504) {
      throw new Error(
        "MediConnect is temporarily unavailable. Please wait a moment and try again.",
      );
    }
    if (resp.status >= 500) {
      throw new Error(
        "Something went wrong on our side. Please try again in a moment or contact support.",
      );
    }
    throw new Error("We couldn't complete your request. Please check your details and try again.");
  }
  return data as T;
}

export function loginHospitalAdminWithPassword(
  email: string,
  password: string,
): Promise<HospitalAdminAuthLoginResponse> {
  return authFetch<HospitalAdminAuthLoginResponse>("/api/v1/auth/hospital-admin/login", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
}

export function getHospitalAdminActivationStatus(
  token: string,
): Promise<HospitalAdminActivationStatusResponse> {
  const q = new URLSearchParams({ token });
  return authFetch<HospitalAdminActivationStatusResponse>(
    `/api/v1/auth/hospital-admin/activation-status?${q.toString()}`,
    { method: "GET" },
  );
}

export function activateHospitalAdminAccount(payload: {
  token: string;
  password: string;
  confirm_password: string;
  accept_terms: boolean;
}): Promise<{ status: string; email: string; hospital_name: string | null; message: string }> {
  return authFetch("/api/v1/auth/hospital-admin/activate", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function forgotHospitalAdminPassword(
  email: string,
): Promise<{ status: string; message: string }> {
  return authFetch("/api/v1/auth/hospital-admin/forgot-password", {
    method: "POST",
    body: JSON.stringify({ email }),
  });
}

export function resetHospitalAdminPassword(payload: {
  token: string;
  new_password: string;
  confirm_password: string;
}): Promise<{ status: string; message: string }> {
  return authFetch("/api/v1/auth/hospital-admin/reset-password", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function getHospitalAdminGoogleConfig(): Promise<GoogleOAuthConfigResponse> {
  return authFetch<GoogleOAuthConfigResponse>("/api/v1/auth/hospital-admin/google/config", {
    method: "GET",
  });
}

export function getHospitalAdminGoogleAuthorizeUrl(): Promise<{
  authorize_url: string;
  state: string;
}> {
  return authFetch("/api/v1/auth/hospital-admin/google/authorize", {
    method: "GET",
  });
}

export function completeHospitalAdminGoogleCallback(
  code: string,
  state: string,
): Promise<HospitalAdminAuthLoginResponse> {
  return authFetch<HospitalAdminAuthLoginResponse>(
    "/api/v1/auth/hospital-admin/google/callback",
    {
      method: "POST",
      body: JSON.stringify({ code, state }),
    },
  );
}
