import type { IPublicClientApplication } from "@azure/msal-browser";
import { MsalProvider } from "@azure/msal-react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { msalInstance } from "./auth/msalConfig";
import { PatientOverviewPage } from "./features/overview/PatientOverviewPage";
import { PlannedFeaturePage } from "./features/planned/PlannedFeaturePage";
import { PatientProfilePage } from "./features/profile/PatientProfilePage";
import { PatientLayout } from "./layouts/PatientLayout";
import { PatientRouteGuard } from "./routes/PatientRouteGuard";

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
      </QueryClientProvider>
    </MsalProvider>
  );
}

export default App;
