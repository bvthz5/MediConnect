import { InteractionStatus, type IPublicClientApplication } from "@azure/msal-browser";
import { MsalProvider, useIsAuthenticated, useMsal } from "@azure/msal-react";
import { TenantProvider } from "@mediconnect/ui";
import { QueryClient, QueryClientProvider, useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { msalInstance } from "./auth/msalConfig";
import { PatientOverviewPage } from "./features/overview/PatientOverviewPage";
import { PlannedFeaturePage } from "./features/planned/PlannedFeaturePage";
import { PatientProfilePage } from "./features/profile/PatientProfilePage";
import { PatientLayout } from "./layouts/PatientLayout";
import {
  patientApiClient,
  registerPatientHospitalIdProvider,
  registerPatientUnauthorizedHandler,
} from "./lib/api";
import { PatientRouteGuard } from "./routes/PatientRouteGuard";

const PATIENT_TENANT_ROLES = ["Patient"] as const;

function PatientTenantWrapper({ children }: { children: ReactNode }) {
  const isAuthenticated = useIsAuthenticated();
  const { instance, accounts, inProgress } = useMsal();
  const queryClient = useQueryClient();
  const activeHospitalIdRef = useRef<number | null>(null);

  const activeAccount = instance.getActiveAccount() ?? accounts[0] ?? null;
  const isMsalBusy = inProgress !== InteractionStatus.None;

  useLayoutEffect(() => {
    registerPatientHospitalIdProvider?.(() => activeHospitalIdRef.current);
    registerPatientUnauthorizedHandler?.(() => {
      activeHospitalIdRef.current = null;
      // Preserve patient-identity-me error state for onboarding flow while clearing cached clinical/profile data.
      queryClient.removeQueries({ queryKey: ["patient-profile"] });
      queryClient.removeQueries({ queryKey: ["patient-consents"] });
    });
    return () => {
      registerPatientHospitalIdProvider?.(null);
      registerPatientUnauthorizedHandler?.(null);
      activeHospitalIdRef.current = null;
    };
  }, [queryClient]);

  const identityQuery = useQuery({
    queryKey: [
      "patient-identity-me",
      activeAccount?.homeAccountId ?? activeAccount?.username ?? "none",
    ],
    queryFn: () => patientApiClient.getCurrentPrincipal(),
    enabled: isAuthenticated && !isMsalBusy,
    retry: false,
  });

  const handleActiveHospitalChange = useCallback((hospitalId: number | null) => {
    activeHospitalIdRef.current = hospitalId;
  }, []);

  const handleHospitalSwitch = useCallback(
    (nextHospitalId: number | null, prevHospitalId: number | null) => {
      activeHospitalIdRef.current = nextHospitalId;
      void queryClient.cancelQueries({ queryKey: ["patient-appointments"] });
      void queryClient.cancelQueries({ queryKey: ["patient-prescriptions"] });
      void queryClient.cancelQueries({ queryKey: ["patient-documents"] });
      if (prevHospitalId !== null) {
        queryClient.removeQueries({ queryKey: ["patient-appointments", prevHospitalId] });
        queryClient.removeQueries({ queryKey: ["patient-prescriptions", prevHospitalId] });
        queryClient.removeQueries({ queryKey: ["patient-documents", prevHospitalId] });
      }
    },
    [queryClient],
  );

  return (
    <TenantProvider
      principal={identityQuery.data ?? null}
      allowedRoles={PATIENT_TENANT_ROLES}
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
        <PatientTenantWrapper>
          <BrowserRouter>
          <Routes>
            <Route element={<PatientLayout />}>
              <Route path="/" element={<PatientOverviewPage />} />
              <Route
                path="/doctors"
                element={
                  <PatientRouteGuard>
                    <PlannedFeaturePage
                      title="Doctor Discovery"
                      phase="Phase 6"
                      summary="Search active doctors by department and specialization and inspect available slots."
                    />
                  </PatientRouteGuard>
                }
              />
              <Route
                path="/appointments"
                element={
                  <PatientRouteGuard>
                    <PlannedFeaturePage
                      title="Appointments & Waiting List"
                      phase="Phase 7"
                      summary="Book, reschedule, and cancel outpatient appointments with concurrency-safe slot locking."
                    />
                  </PatientRouteGuard>
                }
              />
              <Route
                path="/prescriptions"
                element={
                  <PatientRouteGuard>
                    <PlannedFeaturePage
                      title="Electronic Prescriptions & Medical Documents"
                      phase="Phase 8"
                      summary="View released prescriptions and medical documents via short-lived authorized SAS links."
                    />
                  </PatientRouteGuard>
                }
              />
              <Route
                path="/telehealth"
                element={
                  <PatientRouteGuard>
                    <PlannedFeaturePage
                      title="Telehealth Video Consultations"
                      phase="Phase 9"
                      summary="Join eligible online consultations using Azure Communication Services."
                    />
                  </PatientRouteGuard>
                }
              />
              <Route
                path="/profile"
                element={
                  <PatientRouteGuard>
                    <PatientProfilePage />
                  </PatientRouteGuard>
                }
              />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Route>
          </Routes>
        </BrowserRouter>
        </PatientTenantWrapper>
      </QueryClientProvider>
    </MsalProvider>
  );
}

export default App;
