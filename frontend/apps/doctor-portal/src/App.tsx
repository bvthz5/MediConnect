import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { DoctorLayout } from "./layouts/DoctorLayout";
import { DoctorOverviewPage } from "./features/overview/DoctorOverviewPage";
import { PlannedDoctorModulePage } from "./features/planned/PlannedDoctorModulePage";

export function App() {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: {
        refetchOnWindowFocus: false,
        staleTime: 30_000,
      },
    },
  });

  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <Routes>
          <Route element={<DoctorLayout />}>
            <Route path="/" element={<DoctorOverviewPage />} />
            <Route
              path="/schedule"
              element={
                <PlannedDoctorModulePage
                  title="Daily Schedule & Availability"
                  phase="Phase 5"
                  summary="View chronological daily appointments, configured working hours, and leave periods."
                />
              }
            />
            <Route
              path="/patients"
              element={
                <PlannedDoctorModulePage
                  title="Entitled Patient Records"
                  phase="Phase 5"
                  summary="Access patient history strictly where an authorized care relationship exists (every read audited)."
                />
              }
            />
            <Route
              path="/consultations"
              element={
                <PlannedDoctorModulePage
                  title="Consultations & Versioned Clinical Notes"
                  phase="Phase 8"
                  summary="Open eligible appointments, author append-only versioned notes, and complete consultations."
                />
              }
            />
            <Route
              path="/prescriptions"
              element={
                <PlannedDoctorModulePage
                  title="Electronic Prescriptions"
                  phase="Phase 8"
                  summary="Issue structured e-prescriptions, generate private PDFs, and track formal amendments."
                />
              }
            />
            <Route
              path="/telehealth"
              element={
                <PlannedDoctorModulePage
                  title="Telehealth Video Sessions"
                  phase="Phase 9"
                  summary="Join eligible online consultations using Azure Communication Services."
                />
              }
            />
            <Route
              path="/profile"
              element={
                <PlannedDoctorModulePage
                  title="Doctor Profile & Leave"
                  phase="Phase 5"
                  summary="Review assigned departments/specializations and permitted professional details."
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
