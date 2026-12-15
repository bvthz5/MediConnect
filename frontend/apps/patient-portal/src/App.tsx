import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { PatientLayout } from "./layouts/PatientLayout";
import { PatientOverviewPage } from "./features/overview/PatientOverviewPage";
import { PlannedFeaturePage } from "./features/planned/PlannedFeaturePage";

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

export function App() {
  const queryClient = createQueryClient();

  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <Routes>
          <Route element={<PatientLayout />}>
            <Route path="/" element={<PatientOverviewPage />} />
            <Route
              path="/doctors"
              element={
                <PlannedFeaturePage
                  title="Doctor Discovery"
                  phase="Phase 6"
                  summary="Search active doctors by department and specialization and inspect available slots."
                />
              }
            />
            <Route
              path="/appointments"
              element={
                <PlannedFeaturePage
                  title="Appointments & Waiting List"
                  phase="Phase 7"
                  summary="Book, reschedule, and cancel outpatient appointments with concurrency-safe slot locking."
                />
              }
            />
            <Route
              path="/prescriptions"
              element={
                <PlannedFeaturePage
                  title="Electronic Prescriptions & Medical Documents"
                  phase="Phase 8"
                  summary="View released prescriptions and medical documents via short-lived authorized SAS links."
                />
              }
            />
            <Route
              path="/telehealth"
              element={
                <PlannedFeaturePage
                  title="Telehealth Video Consultations"
                  phase="Phase 9"
                  summary="Join eligible online consultations using Azure Communication Services."
                />
              }
            />
            <Route
              path="/profile"
              element={
                <PlannedFeaturePage
                  title="Patient Profile & Consent"
                  phase="Phase 6"
                  summary="Manage permitted patient demographics and SMS/email communication consent."
                />
              }
            />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  );
}

export default App;
