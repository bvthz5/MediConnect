import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";

export type TenantRoleName = "SuperAdmin" | "HospitalAdmin" | "Doctor" | "Patient";

export type TenantHospitalStatus = "Active" | "Inactive" | "Suspended" | "Pending";

export interface HospitalMembershipSummary {
  hospital_id: number;
  hospital_code: string;
  hospital_name: string;
  hospital_status: TenantHospitalStatus;
  role: TenantRoleName;
  is_active: boolean;
}

export interface TenantPrincipal {
  roles: readonly TenantRoleName[];
  hospital_memberships?: readonly HospitalMembershipSummary[];
}

export interface TenantContextValue {
  /** Authorized active hospital memberships for the current principal & portal roles. */
  authorizedHospitals: readonly HospitalMembershipSummary[];
  /** Currently selected hospital ID (null if unselected, SuperAdmin, or no membership). */
  selectedHospitalId: number | null;
  /** Full summary of the currently selected hospital, if any. */
  selectedHospital: HospitalMembershipSummary | null;
  /** True when the backend principal explicitly included hospital_memberships. */
  hasMembershipContract: boolean;
  /** True when the user holds >1 authorized hospital and must explicitly choose one. */
  requiresExplicitSelection: boolean;
  /** Select an authorized hospital ID; rejects any ID not in authorizedHospitals. */
  selectHospital: (hospitalId: number) => boolean;
  /** Clear the active hospital selection (e.g., on sign-out or session expiration). */
  clearTenantContext: () => void;
}

const TenantContext = createContext<TenantContextValue | null>(null);

export interface TenantProviderProps {
  principal: TenantPrincipal | null;
  allowedRoles: readonly TenantRoleName[];
  onHospitalSwitch?: (nextHospitalId: number | null, prevHospitalId: number | null) => void;
  onActiveHospitalChange?: (hospitalId: number | null) => void;
  children: ReactNode;
}

export function filterAuthorizedHospitals(
  principal: TenantPrincipal | null,
  allowedRoles: readonly TenantRoleName[],
): HospitalMembershipSummary[] {
  if (!principal || !Array.isArray(principal.hospital_memberships)) {
    return [];
  }
  const hasAllowedRole = principal.roles.some(
    (role) => role !== "SuperAdmin" && allowedRoles.includes(role),
  );
  if (!hasAllowedRole) {
    return [];
  }
  const seen = new Set<number>();
  const valid: HospitalMembershipSummary[] = [];
  for (const membership of principal.hospital_memberships) {
    if (
      membership.is_active &&
      membership.hospital_status === "Active" &&
      membership.role !== "SuperAdmin" &&
      allowedRoles.includes(membership.role) &&
      principal.roles.includes(membership.role) &&
      Number.isInteger(membership.hospital_id) &&
      membership.hospital_id > 0 &&
      !seen.has(membership.hospital_id)
    ) {
      seen.add(membership.hospital_id);
      valid.push(membership);
    }
  }
  return valid;
}

const SESSION_STORAGE_KEY = "mediconnect_active_hospital_id";

function readPersistedHospitalId(): number | null {
  if (typeof window === "undefined") {
    return null;
  }
  try {
    const raw = window.sessionStorage.getItem(SESSION_STORAGE_KEY);
    if (!raw || !/^\d+$/.test(raw)) {
      return null;
    }
    const parsed = Number(raw);
    return Number.isSafeInteger(parsed) && parsed > 0 ? parsed : null;
  } catch {
    return null;
  }
}

function writePersistedHospitalId(hospitalId: number | null): void {
  if (typeof window === "undefined") {
    return;
  }
  try {
    if (hospitalId === null) {
      window.sessionStorage.removeItem(SESSION_STORAGE_KEY);
    } else {
      window.sessionStorage.setItem(SESSION_STORAGE_KEY, String(hospitalId));
    }
  } catch {
    // Ignore storage quota or privacy-mode errors.
  }
}

/**
 * Shared frontend tenant-context provider.
 * Security Note: Selection is strictly constrained to backend-returned memberships and never
 * persisted to localStorage or read from URL/query parameters. Session restoration is always
 * re-validated against backend-returned memberships; backend X-Hospital-ID validation remains authoritative.
 */
export function TenantProvider({
  principal,
  allowedRoles,
  onHospitalSwitch,
  onActiveHospitalChange,
  children,
}: TenantProviderProps) {
  const [manualSelection, setManualSelection] = useState<number | null>(() =>
    readPersistedHospitalId(),
  );

  const hasMembershipContract = Array.isArray(principal?.hospital_memberships);

  const authorizedHospitals = useMemo(
    () => filterAuthorizedHospitals(principal, allowedRoles),
    [principal, allowedRoles],
  );

  const selectedHospitalId = useMemo(() => {
    if (authorizedHospitals.length === 0) {
      return null;
    }
    if (
      manualSelection !== null &&
      authorizedHospitals.some((h) => h.hospital_id === manualSelection)
    ) {
      return manualSelection;
    }
    if (authorizedHospitals.length === 1) {
      return authorizedHospitals[0]!.hospital_id;
    }
    return null;
  }, [authorizedHospitals, manualSelection]);

  const prevSelectedHospitalIdRef = useRef<number | null>(selectedHospitalId);

  // Sync active hospital ID before any child useEffect (e.g. React Query fetches) runs,
  // and clear old-hospital cached data if membership changes alter the active hospital.
  useLayoutEffect(() => {
    const prevHospitalId = prevSelectedHospitalIdRef.current;
    onActiveHospitalChange?.(selectedHospitalId);
    if (prevHospitalId !== selectedHospitalId) {
      prevSelectedHospitalIdRef.current = selectedHospitalId;
      if (prevHospitalId !== null) {
        onHospitalSwitch?.(selectedHospitalId, prevHospitalId);
      }
    }
  }, [onActiveHospitalChange, onHospitalSwitch, selectedHospitalId]);

  // Clear stale manual selection when user changes or loses membership.
  useEffect(() => {
    if (!hasMembershipContract) {
      return;
    }
    if (
      manualSelection !== null &&
      !authorizedHospitals.some((h) => h.hospital_id === manualSelection)
    ) {
      setManualSelection(null);
      writePersistedHospitalId(null);
    }
  }, [authorizedHospitals, hasMembershipContract, manualSelection]);

  const selectHospital = useCallback(
    (hospitalId: number): boolean => {
      if (!authorizedHospitals.some((h) => h.hospital_id === hospitalId)) {
        return false;
      }
      if (hospitalId !== selectedHospitalId) {
        prevSelectedHospitalIdRef.current = hospitalId;
        onHospitalSwitch?.(hospitalId, selectedHospitalId);
        setManualSelection(hospitalId);
        writePersistedHospitalId(hospitalId);
      }
      return true;
    },
    [authorizedHospitals, onHospitalSwitch, selectedHospitalId],
  );

  const clearTenantContext = useCallback(() => {
    if (selectedHospitalId !== null) {
      prevSelectedHospitalIdRef.current = null;
      onHospitalSwitch?.(null, selectedHospitalId);
    }
    setManualSelection(null);
    writePersistedHospitalId(null);
    onActiveHospitalChange?.(null);
  }, [onActiveHospitalChange, onHospitalSwitch, selectedHospitalId]);

  const selectedHospital = useMemo(
    () => authorizedHospitals.find((h) => h.hospital_id === selectedHospitalId) ?? null,
    [authorizedHospitals, selectedHospitalId],
  );

  const value = useMemo<TenantContextValue>(
    () => ({
      authorizedHospitals,
      selectedHospitalId,
      selectedHospital,
      hasMembershipContract,
      requiresExplicitSelection: authorizedHospitals.length > 1 && selectedHospitalId === null,
      selectHospital,
      clearTenantContext,
    }),
    [
      authorizedHospitals,
      clearTenantContext,
      hasMembershipContract,
      selectHospital,
      selectedHospital,
      selectedHospitalId,
    ],
  );

  return <TenantContext.Provider value={value}>{children}</TenantContext.Provider>;
}

export function useTenantContext(): TenantContextValue {
  const ctx = useContext(TenantContext);
  if (!ctx) {
    throw new Error("useTenantContext must be used within a TenantProvider.");
  }
  return ctx;
}
