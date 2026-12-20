/**
 * Client-side session hardening utilities for SuperAdmin and HospitalAdmin workspaces:
 * - Cross-tab logout & session-expiry synchronization (BroadcastChannel + storage event fallback)
 * - Post-logout history lockout & browser bfcache protection against Back-button dashboard re-entry
 * - Anti-clickjacking frame-busting defense
 */

const AUTH_CHANNEL_NAME = "mediconnect-admin-auth-channel";
const LOGOUT_STORAGE_EVENT_KEY = "mc_admin_auth_broadcast";
const LOGGED_OUT_SESSION_FLAG = "mc_admin_signed_out";

export type SessionBroadcastKind = "logout" | "session_expired" | "idle_timeout";

export interface SessionBroadcastEvent {
  kind: SessionBroadcastKind;
  reason?: string;
  timestamp: number;
}

export function isProtectedAdminPath(pathname: string): boolean {
  const normalized = pathname.trim().toLowerCase();
  if (!normalized || normalized === "/login" || normalized.startsWith("/onboarding/")) {
    return false;
  }
  return (
    normalized === "/" ||
    normalized.startsWith("/platform") ||
    normalized.startsWith("/hospital") ||
    normalized === "/departments" ||
    normalized === "/specializations" ||
    normalized === "/configuration" ||
    normalized === "/doctors" ||
    normalized === "/schedules" ||
    normalized === "/reporting"
  );
}

export function markLoggedOutFlag(): void {
  try {
    window.sessionStorage.setItem(LOGGED_OUT_SESSION_FLAG, "1");
  } catch {
    // Ignore restricted storage environments.
  }
}

export function clearLoggedOutFlag(): void {
  try {
    window.sessionStorage.removeItem(LOGGED_OUT_SESSION_FLAG);
  } catch {
    // Ignore restricted storage environments.
  }
}

export function hasLoggedOutFlag(): boolean {
  try {
    return window.sessionStorage.getItem(LOGGED_OUT_SESSION_FLAG) === "1";
  } catch {
    return false;
  }
}

/**
 * Replaces the active browser history entry with /login so clicking the browser
 * Back button after sign-out cannot re-open cached dashboard routes.
 */
export function lockHistoryToLogin(): void {
  if (typeof window === "undefined") {
    return;
  }
  try {
    if (window.location.pathname !== "/login") {
      window.history.replaceState({ mcLoggedOut: true }, "", "/login");
    }
  } catch {
    // Ignore history API errors in sandboxed iframes or tests.
  }
}

export function broadcastSessionEvent(kind: SessionBroadcastKind, reason?: string): void {
  if (typeof window === "undefined") {
    return;
  }
  const payload: SessionBroadcastEvent = {
    kind,
    reason,
    timestamp: Date.now(),
  };

  try {
    if (typeof BroadcastChannel !== "undefined") {
      const channel = new BroadcastChannel(AUTH_CHANNEL_NAME);
      channel.postMessage(payload);
      channel.close();
    }
  } catch {
    // Fall back to localStorage event below.
  }

  try {
    window.localStorage.setItem(LOGOUT_STORAGE_EVENT_KEY, JSON.stringify(payload));
    window.localStorage.removeItem(LOGOUT_STORAGE_EVENT_KEY);
  } catch {
    // Ignore restricted storage environments.
  }
}

export function subscribeSessionBroadcast(
  onEvent: (event: SessionBroadcastEvent) => void,
): () => void {
  if (typeof window === "undefined") {
    return () => undefined;
  }

  let channel: BroadcastChannel | null = null;
  try {
    if (typeof BroadcastChannel !== "undefined") {
      channel = new BroadcastChannel(AUTH_CHANNEL_NAME);
      channel.onmessage = (ev: MessageEvent) => {
        const data = ev.data as Partial<SessionBroadcastEvent> | null;
        if (data && typeof data.kind === "string") {
          onEvent({
            kind: data.kind as SessionBroadcastKind,
            reason: typeof data.reason === "string" ? data.reason : undefined,
            timestamp: typeof data.timestamp === "number" ? data.timestamp : Date.now(),
          });
        }
      };
    }
  } catch {
    channel = null;
  }

  const handleStorage = (ev: StorageEvent) => {
    if (ev.key !== LOGOUT_STORAGE_EVENT_KEY || !ev.newValue) {
      return;
    }
    try {
      const parsed = JSON.parse(ev.newValue) as Partial<SessionBroadcastEvent>;
      if (parsed && typeof parsed.kind === "string") {
        onEvent({
          kind: parsed.kind as SessionBroadcastKind,
          reason: typeof parsed.reason === "string" ? parsed.reason : undefined,
          timestamp: typeof parsed.timestamp === "number" ? parsed.timestamp : Date.now(),
        });
      }
    } catch {
      // Ignore malformed payloads.
    }
  };

  window.addEventListener("storage", handleStorage);
  return () => {
    window.removeEventListener("storage", handleStorage);
    try {
      channel?.close();
    } catch {
      // Ignore close error.
    }
  };
}

/**
 * Defense-in-depth anti-clickjacking check complementing X-Frame-Options: DENY / CSP frame-ancestors.
 */
export function enforceAntiClickjacking(): void {
  if (typeof window === "undefined") {
    return;
  }
  try {
    if (window.top && window.top !== window.self) {
      window.top.location.href = window.self.location.href;
    }
  } catch {
    // Cross-origin frame access blocked by browser SOP — clear page body so clickjacking fails.
    if (document.body) {
      document.body.innerHTML = "";
    }
  }
}
