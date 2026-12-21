import { InteractionStatus, type IPublicClientApplication } from "@azure/msal-browser";
import { MsalProvider, useIsAuthenticated, useMsal } from "@azure/msal-react";
import { TenantProvider } from "@mediconnect/ui";
import { QueryClient, QueryClientProvider, useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { msalInstance } from "./auth/msalConfig";
import { DoctorOverviewPage } from "./features/overview/DoctorOverviewPage";
import { PlannedDoctorModulePage } from "./features/planned/PlannedDoctorModulePage";
import { DoctorLayout } from "./layouts/DoctorLayout";
import {
  doctorApiClient,
  registerDoctorHospitalIdProvider,
  registerDoctorUnauthorizedHandler,
} from "./lib/api";
import { DoctorRouteGuard } from "./routes/DoctorRouteGuard";

const DOCTOR_TENANT_ROLES = ["Doctor"] as const;

function DoctorTenantWrapper({ children }: { children: ReactNode }) {
  const isAuthenticated = useIsAuthenticated();
  const { instance, accounts, inProgress } = useMsal();
  const queryClient = useQueryClient();
  const activeHospitalIdRef = useRef<number | null>(null);

  const activeAccount = instance.getActiveAccount() ?? accounts[0] ?? null;
  const isMsalBusy = inProgress !== InteractionStatus.None;

  useLayoutEffect(() => {
    registerDoctorHospitalIdProvider?.(() => activeHospitalIdRef.current);
    registerDoctorUnauthorizedHandler?.(() => {
      activeHospitalIdRef.current = null;
      queryClient.clear();
    });
    return () => {
      registerDoctorHospitalIdProvider?.(null);
      registerDoctorUnauthorizedHandler?.(null);
      activeHospitalIdRef.current = null;
    };
  }, [queryClient]);

  const identityQuery = useQuery({
    queryKey: [
      "doctor-identity-me",
      activeAccount?.homeAccountId ?? activeAccount?.username ?? "none",
    ],
    queryFn: () => doctorApiClient.getCurrentPrincipal(),
    enabled: isAuthenticated && !isMsalBusy,
    retry: false,
  });

  const handleActiveHospitalChange = useCallback((hospitalId: number | null) => {
    activeHospitalIdRef.current = hospitalId;
  }, []);

  const handleHospitalSwitch = useCallback(
    (nextHospitalId: number | null, prevHospitalId: number | null) => {
      activeHospitalIdRef.current = nextHospitalId;
      void queryClient.cancelQueries({ queryKey: ["doctor-schedule"] });
      void queryClient.cancelQueries({ queryKey: ["doctor-patients"] });
      if (prevHospitalId !== null) {
        queryClient.removeQueries({ queryKey: ["doctor-schedule", prevHospitalId] });
        queryClient.removeQueries({ queryKey: ["doctor-patients", prevHospitalId] });
      }
    },
    [queryClient],
  );

  return (
    <TenantProvider
      principal={identityQuery.data ?? null}
      allowedRoles={DOCTOR_TENANT_ROLES}
      onActiveHospitalChange={handleActiveHospitalChange}
      onHospitalSwitch={handleHospitalSwitch}
    >
      {children}
    </TenantProvider>
  );
}

function createQueryClient() {
  return new QueryClient({
    defaultOptions: {
      queries: {
        refetchOnWindowFocus: false,
        staleTime: 30_000,
      },
    },
  });
}

export interface AppProps {
  msal?: IPublicClientApplication;
}

export function App({ msal = msalInstance }: AppProps) {
  const [queryClient] = useState(createQueryClient);

  return (
    <MsalProvider instance={msal}>
      <QueryClientProvider client={queryClient}>
        <DoctorTenantWrapper>
          <BrowserRouter>
            <Routes>
              <Route element={<DoctorLayout />}>
                <Route
                  path="/"
                  element={
                    <DoctorRouteGuard requireHospitalContext={false}>
                      <DoctorOverviewPage />
                    </DoctorRouteGuard>
                  }
                />
              <Route
                path="/schedule"
                element={
                  <DoctorRouteGuard>
                    <PlannedDoctorModulePage
                      title="Daily Schedule & Availability"
                      phase="Phase 5"
                      summary="View chronological daily appointments, configured working hours, and leave periods."
                    />
                  </DoctorRouteGuard>
                }
              />
              <Route
                path="/patients"
                element={
                  <DoctorRouteGuard>
                    <PlannedDoctorModulePage
                      title="Entitled Patient Records"
                      phase="Phase 5"
                      summary="Access patient history strictly where an authorized care relationship exists (every read audited)."
                    />
                  </DoctorRouteGuard>
                }
              />
              <Route
                path="/consultations"
                element={
                  <DoctorRouteGuard>
                    <PlannedDoctorModulePage
                      title="Consultations & Versioned Clinical Notes"
                      phase="Phase 8"
                      summary="Open eligible appointments, author append-only versioned notes, and complete consultations."
                    />
                  </DoctorRouteGuard>
                }
              />
              <Route
                path="/prescriptions"
                element={
                  <DoctorRouteGuard>
                    <PlannedDoctorModulePage
                      title="Electronic Prescriptions"
                      phase="Phase 8"
                      summary="Issue structured e-prescriptions, generate private PDFs, and track formal amendments."
                    />
                  </DoctorRouteGuard>
                }
              />
              <Route
                path="/telehealth"
                element={
                  <DoctorRouteGuard>
                    <PlannedDoctorModulePage
                      title="Telehealth Video Sessions"
                      phase="Phase 9"
                      summary="Join eligible online consultations using Azure Communication Services."
                    />
                  </DoctorRouteGuard>
                }
              />
              <Route
                path="/profile"
                element={
                  <DoctorRouteGuard>
                    <PlannedDoctorModulePage
                      title="Doctor Profile & Leave"
                      phase="Phase 5"
                      summary="Review assigned departments/specializations and permitted professional details."
                    />
                  </DoctorRouteGuard>
                }
              />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Route>
          </Routes>
        </BrowserRouter>
        </DoctorTenantWrapper>
      </QueryClientProvider>
    </MsalProvider>
  );
}

export default App;
