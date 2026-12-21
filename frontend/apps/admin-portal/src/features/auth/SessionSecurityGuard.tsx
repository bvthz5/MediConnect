import { useCallback, useEffect, useRef, useState } from "react";
import { acquireAdminApiAccessToken } from "../../auth/msalConfig";
import { useAdminAuth } from "../../auth/useAdminAuth";
import { AdminIcon } from "../../components/AdminIcon";

export interface SessionSecurityGuardProps {
  /** Total idle duration before automatic sign-out (default: 15 minutes). */
  idleTimeoutMs?: number;
  /** Warning window before automatic sign-out (default: 2 minutes). */
  warningWindowMs?: number;
}

const DEFAULT_IDLE_TIMEOUT_MS = 15 * 60 * 1000;
const DEFAULT_WARNING_WINDOW_MS = 2 * 60 * 1000;

function formatCountdown(seconds: number): string {
  const safe = Math.max(0, Math.ceil(seconds));
  const mins = Math.floor(safe / 60);
  const secs = safe % 60;
  return `${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
}

/**
 * Privileged healthcare session guard for SuperAdmin and HospitalAdmin workspaces.
 * Automatically warns before idle timeout, supports seamless refresh-token continuation,
 * and signs out + wipes tokens automatically when the idle limit expires.
 */
export function SessionSecurityGuard({
  idleTimeoutMs = DEFAULT_IDLE_TIMEOUT_MS,
  warningWindowMs = DEFAULT_WARNING_WINDOW_MS,
}: SessionSecurityGuardProps) {
  const { status, signOut } = useAdminAuth();
  const [warningOpen, setWarningOpen] = useState(false);
  const [remainingSeconds, setRemainingSeconds] = useState(
    Math.ceil(warningWindowMs / 1000),
  );
  const [extending, setExtending] = useState(false);

  const lastActivityRef = useRef<number>(Date.now());
  const signedOutRef = useRef<boolean>(false);
  const warningOpenRef = useRef<boolean>(false);

  useEffect(() => {
    warningOpenRef.current = warningOpen;
  }, [warningOpen]);

  const recordActivity = useCallback(() => {
    // Once the warning modal is visible, require an explicit click on "Continue Session"
    // so accidental mouse movement doesn't silently dismiss a security lock prompt.
    if (warningOpenRef.current) {
      return;
    }
    lastActivityRef.current = Date.now();
  }, []);

  const handleContinueSession = useCallback(async () => {
    setExtending(true);
    try {
      await acquireAdminApiAccessToken({
        forceRefresh: true,
        allowInteractiveRedirect: false,
      });
    } catch {
      // If token refresh fails, subsequent API calls will trigger centralized 401 handling.
    } finally {
      lastActivityRef.current = Date.now();
      setWarningOpen(false);
      setRemainingSeconds(Math.ceil(warningWindowMs / 1000));
      setExtending(false);
    }
  }, [warningWindowMs]);

  useEffect(() => {
    if (status !== "authorized") {
      setWarningOpen(false);
      signedOutRef.current = false;
      return;
    }

    lastActivityRef.current = Date.now();
    signedOutRef.current = false;

    const events: readonly (keyof WindowEventMap)[] = [
      "pointerdown",
      "keydown",
      "scroll",
      "touchstart",
    ];
    for (const ev of events) {
      window.addEventListener(ev, recordActivity, { passive: true });
    }

    const tick = window.setInterval(() => {
      if (signedOutRef.current) {
        return;
      }
      const elapsed = Date.now() - lastActivityRef.current;
      const remainingMs = idleTimeoutMs - elapsed;

      if (remainingMs <= 0) {
        signedOutRef.current = true;
        setWarningOpen(false);
        void signOut(
          "Your administrator session was automatically signed out due to inactivity to protect healthcare data.",
        );
        return;
      }

      if (remainingMs <= warningWindowMs) {
        setWarningOpen(true);
        setRemainingSeconds(Math.ceil(remainingMs / 1000));
      } else if (warningOpenRef.current) {
        setWarningOpen(false);
      }
    }, 1000);

    return () => {
      window.clearInterval(tick);
      for (const ev of events) {
        window.removeEventListener(ev, recordActivity);
      }
    };
  }, [idleTimeoutMs, recordActivity, signOut, status, warningWindowMs]);

  if (!warningOpen || status !== "authorized") {
    return null;
  }

  return (
    <div
      role="alertdialog"
      aria-modal="true"
      aria-labelledby="idle-timeout-title"
      aria-describedby="idle-timeout-desc"
      className="fixed inset-0 z-[80] flex items-center justify-center p-4"
    >
      <div className="mc-overlay-in fixed inset-0 bg-[#0B1528]/65" aria-hidden="true" />
      <div className="mc-modal-in relative z-10 w-full max-w-md rounded-xl border border-amber-200 bg-white p-6 shadow-2xl">
        <div className="flex items-start gap-3">
          <span className="inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-amber-50 text-amber-700">
            <AdminIcon name="clock" className="h-5 w-5" />
          </span>
          <div className="min-w-0 flex-1">
            <h3 id="idle-timeout-title" className="text-base font-semibold text-slate-900">
              Administrator Session Expiring Soon
            </h3>
            <p id="idle-timeout-desc" className="mt-1.5 text-sm leading-relaxed text-slate-600">
              For healthcare security compliance, inactive sessions are automatically signed out
              and all cached access tokens are cleared.
            </p>
          </div>
        </div>

        <div className="mt-4 flex items-center justify-between rounded-lg border border-amber-200/80 bg-amber-50/70 px-4 py-3">
          <span className="text-xs font-medium text-amber-900">Automatic sign-out in</span>
          <span className="font-mono text-lg font-bold tabular-nums text-amber-800">
            {formatCountdown(remainingSeconds)}
          </span>
        </div>

        <div className="mt-5 flex justify-end gap-2">
          <button
            type="button"
            disabled={extending}
            onClick={() => void signOut()}
            className="rounded-md border border-slate-300 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-50"
          >
            Sign Out Now
          </button>
          <button
            type="button"
            disabled={extending}
            onClick={() => void handleContinueSession()}
            className="rounded-md bg-teal-700 px-4 py-2 text-xs font-semibold text-white hover:bg-teal-800 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-500 disabled:opacity-50"
          >
            {extending ? "Refreshing Token..." : "Continue Session"}
          </button>
        </div>
      </div>
    </div>
  );
}
