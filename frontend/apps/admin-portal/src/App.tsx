import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AdminLayout } from "./layouts/AdminLayout";
import { AdminOverviewPage } from "./features/overview/AdminOverviewPage";
import { PlannedAdminModulePage } from "./features/planned/PlannedAdminModulePage";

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
          <Route element={<AdminLayout />}>
            <Route path="/" element={<AdminOverviewPage />} />
            <Route
              path="/departments"
              element={
                <PlannedAdminModulePage
                  title="Department Management"
                  phase="Phase 4"
                  summary="Create, edit, activate, and deactivate hospital departments without destructive deletes."
                />
              }
            />
            <Route
              path="/specializations"
              element={
                <PlannedAdminModulePage
                  title="Specialization Management"
                  phase="Phase 4"
                  summary="Maintain the controlled list of clinical specializations used for doctor discovery."
                />
              }
            />
            <Route
              path="/doctors"
              element={
                <PlannedAdminModulePage
                  title="Doctor Onboarding & Assignments"
                  phase="Phase 4"
                  summary="Register doctors, assign departments and specializations, and manage activation status."
                />
              }
            />
            <Route
              path="/schedules"
              element={
                <PlannedAdminModulePage
                  title="Doctor Schedules, Leave & Hospital Holidays"
                  phase="Phase 4"
                  summary="Configure recurring working hours, leave periods, holidays, and appointment slot generation."
                />
              }
            />
            <Route
              path="/configuration"
              element={
                <PlannedAdminModulePage
                  title="Hospital Configuration"
                  phase="Phase 4"
                  summary="Manage hospital time zone, reminder timing, and operational settings stored in HospitalConfiguration."
                />
              }
            />
            <Route
              path="/reporting"
              element={
                <PlannedAdminModulePage
                  title="Operational Reporting"
                  phase="Phase 4+"
                  summary="View aggregate booking trends, no-show rates, and utilization summaries."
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
