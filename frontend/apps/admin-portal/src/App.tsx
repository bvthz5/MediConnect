import type { IPublicClientApplication } from "@azure/msal-browser";
import { MsalProvider } from "@azure/msal-react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AdminAuthProvider } from "./auth/AdminAuthContext";
import { msalInstance } from "./auth/msalConfig";
import { AdminLoginPage } from "./features/auth/AdminLoginPage";
import { AdminOverviewPage } from "./features/overview/AdminOverviewPage";
import { PlannedAdminModulePage } from "./features/planned/PlannedAdminModulePage";
import { AdminLayout } from "./layouts/AdminLayout";
import { AdminRouteGuard } from "./routes/AdminRouteGuard";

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
        <AdminAuthProvider>
          <BrowserRouter>
            <Routes>
              <Route path="/login" element={<AdminLoginPage />} />
              <Route element={<AdminLayout />}>
                <Route
                  path="/"
                  element={
                    <AdminRouteGuard>
                      <AdminOverviewPage />
                    </AdminRouteGuard>
                  }
                />
                <Route
                  path="/departments"
                  element={
                    <AdminRouteGuard>
                      <PlannedAdminModulePage
                        title="Departments"
                        phase="Phase 4"
                        summary="Create, edit, activate, and deactivate hospital departments without destructive deletes."
                        plannedCapabilities={[
                          "View and search active/inactive hospital departments",
                          "Create and update department names and descriptions",
                          "Soft-deactivate departments while preserving appointment history",
                        ]}
                      />
                    </AdminRouteGuard>
                  }
                />
                <Route
                  path="/specializations"
                  element={
                    <AdminRouteGuard>
                      <PlannedAdminModulePage
                        title="Specializations"
                        phase="Phase 4"
                        summary="Maintain the controlled list of clinical specializations used for doctor discovery."
                        plannedCapabilities={[
                          "Manage standardized clinical specialization catalog",
                          "Toggle specialization availability without breaking historical records",
                        ]}
                      />
                    </AdminRouteGuard>
                  }
                />
                <Route
                  path="/doctors"
                  element={
                    <AdminRouteGuard>
                      <PlannedAdminModulePage
                        title="Doctors"
                        phase="Phase 4"
                        summary="Register doctors, assign departments and specializations, and manage activation status."
                        plannedCapabilities={[
                          "Onboard Workforce EntraID doctors and verify registration numbers",
                          "Assign primary departments and clinical specializations",
                          "Activate or deactivate doctor scheduling availability",
                        ]}
                      />
                    </AdminRouteGuard>
                  }
                />
                <Route
                  path="/schedules"
                  element={
                    <AdminRouteGuard>
                      <PlannedAdminModulePage
                        title="Schedules"
                        phase="Phase 4"
                        summary="Configure recurring working hours, leave periods, holidays, and appointment slot generation."
                        plannedCapabilities={[
                          "Manage hospital-wide holidays and closure dates",
                          "Review doctor working hours and leave windows",
                          "Trigger deterministic appointment slot generation",
                        ]}
                      />
                    </AdminRouteGuard>
                  }
                />
                <Route
                  path="/configuration"
                  element={
                    <AdminRouteGuard>
                      <PlannedAdminModulePage
                        title="Configuration"
                        phase="Phase 4"
                        summary="Manage hospital time zone, reminder timing, and operational settings stored in HospitalConfiguration."
                        plannedCapabilities={[
                          "Configure hospital IANA timezone and slot duration policies",
                          "Manage 24h and 1h reminder scheduling parameters",
                        ]}
                      />
                    </AdminRouteGuard>
                  }
                />
                <Route
                  path="/reporting"
                  element={
                    <AdminRouteGuard>
                      <PlannedAdminModulePage
                        title="Reporting"
                        phase="Phase 4+"
                        summary="View aggregate booking trends, no-show rates, and utilization summaries."
                        plannedCapabilities={[
                          "View read-only appointment volume and utilization KPIs",
                          "Monitor department capacity without exposing clinical PHI or audit logs",
                        ]}
                      />
                    </AdminRouteGuard>
                  }
                />
                <Route path="*" element={<Navigate to="/" replace />} />
              </Route>
            </Routes>
          </BrowserRouter>
        </AdminAuthProvider>
      </QueryClientProvider>
    </MsalProvider>
  );
}

export default App;
