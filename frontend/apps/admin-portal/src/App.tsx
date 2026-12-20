import type { IPublicClientApplication } from "@azure/msal-browser";
import { MsalProvider } from "@azure/msal-react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AdminAuthProvider } from "./auth/AdminAuthContext";
import { msalInstance } from "./auth/msalConfig";
import { AdminLoginPage } from "./features/auth/AdminLoginPage";
import { InvitationAcceptancePage } from "./features/auth/InvitationAcceptancePage";
import { WorkspaceSelectionPage } from "./features/auth/WorkspaceSelectionPage";
import { HospitalConfigurationPage } from "./features/configuration/HospitalConfigurationPage";
import { DepartmentsPage } from "./features/master-data/DepartmentsPage";
import { HospitalAuditLogsPage } from "./features/master-data/HospitalAuditLogsPage";
import { SpecializationsPage } from "./features/master-data/SpecializationsPage";
import { AdminOverviewPage } from "./features/overview/AdminOverviewPage";
import { PlannedAdminModulePage } from "./features/planned/PlannedAdminModulePage";
import { PlatformAuditLogsPage } from "./features/platform/PlatformAuditLogsPage";
import { PlatformClinicalDirectoryPage } from "./features/platform/PlatformClinicalDirectoryPage";
import { PlatformDashboardPage } from "./features/platform/PlatformDashboardPage";
import { PlatformHospitalDetailPage } from "./features/platform/PlatformHospitalDetailPage";
import { PlatformHospitalsPage } from "./features/platform/PlatformHospitalsPage";
import { PlatformPeopleAccessPage } from "./features/platform/PlatformPeopleAccessPage";
import { PlatformReportsPage } from "./features/platform/PlatformReportsPage";
import { PlatformRolesPage } from "./features/platform/PlatformRolesPage";
import { PlatformSystemHealthPage } from "./features/platform/PlatformSystemHealthPage";
import { HospitalAdminLayout } from "./layouts/HospitalAdminLayout";
import { PlatformAdminLayout } from "./layouts/PlatformAdminLayout";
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
                <Route path="/onboarding/invitation" element={<InvitationAcceptancePage />} />
                <Route path="/" element={<WorkspaceSelectionPage />} />

                {/* SuperAdmin Platform Administration Workspace (8 Primary Areas) */}
                <Route element={<PlatformAdminLayout />}>
                  <Route
                    path="/platform/overview"
                    element={
                      <AdminRouteGuard requireHospitalContext={false} requiredWorkspace="platform">
                        <PlatformDashboardPage />
                      </AdminRouteGuard>
                    }
                  />
                  <Route
                    path="/platform/hospitals"
                    element={
                      <AdminRouteGuard requireHospitalContext={false} requiredWorkspace="platform">
                        <PlatformHospitalsPage />
                      </AdminRouteGuard>
                    }
                  />
                  <Route
                    path="/platform/hospitals/:hospitalId"
                    element={
                      <AdminRouteGuard requireHospitalContext={false} requiredWorkspace="platform">
                        <PlatformHospitalDetailPage />
                      </AdminRouteGuard>
                    }
                  />
                  <Route
                    path="/platform/people"
                    element={
                      <AdminRouteGuard requireHospitalContext={false} requiredWorkspace="platform">
                        <PlatformPeopleAccessPage />
                      </AdminRouteGuard>
                    }
                  />
                  <Route
                    path="/platform/clinical"
                    element={
                      <AdminRouteGuard requireHospitalContext={false} requiredWorkspace="platform">
                        <PlatformClinicalDirectoryPage />
                      </AdminRouteGuard>
                    }
                  />
                  <Route
                    path="/platform/reports"
                    element={
                      <AdminRouteGuard requireHospitalContext={false} requiredWorkspace="platform">
                        <PlatformReportsPage />
                      </AdminRouteGuard>
                    }
                  />
                  <Route
                    path="/platform/roles"
                    element={
                      <AdminRouteGuard requireHospitalContext={false} requiredWorkspace="platform">
                        <PlatformRolesPage />
                      </AdminRouteGuard>
                    }
                  />
                  <Route
                    path="/platform/audit-logs"
                    element={
                      <AdminRouteGuard requireHospitalContext={false} requiredWorkspace="platform">
                        <PlatformAuditLogsPage />
                      </AdminRouteGuard>
                    }
                  />
                  <Route
                    path="/platform/system-health"
                    element={
                      <AdminRouteGuard requireHospitalContext={false} requiredWorkspace="platform">
                        <PlatformSystemHealthPage />
                      </AdminRouteGuard>
                    }
                  />

                  {/* Backwards-compatible redirects from consolidated/removed platform routes */}
                  <Route
                    path="/platform/dashboard"
                    element={<Navigate to="/platform/overview" replace />}
                  />
                  <Route
                    path="/platform/users"
                    element={<Navigate to="/platform/people" replace />}
                  />
                  <Route
                    path="/platform/hospital-admins"
                    element={<Navigate to="/platform/people?tab=admins" replace />}
                  />
                  <Route
                    path="/platform/master-data"
                    element={<Navigate to="/platform/clinical?tab=specializations" replace />}
                  />
                  <Route
                    path="/platform/settings"
                    element={<Navigate to="/platform/system-health" replace />}
                  />
                  <Route
                    path="/platform/notifications"
                    element={<Navigate to="/platform/overview" replace />}
                  />
                </Route>

                {/* HospitalAdmin Workspace */}
                <Route element={<HospitalAdminLayout />}>
                  <Route
                    path="/hospital/dashboard"
                    element={
                      <AdminRouteGuard requiredWorkspace="hospital">
                        <AdminOverviewPage />
                      </AdminRouteGuard>
                    }
                  />
                  <Route
                    path="/hospital/departments"
                    element={
                      <AdminRouteGuard requiredWorkspace="hospital">
                        <DepartmentsPage />
                      </AdminRouteGuard>
                    }
                  />
                  <Route
                    path="/hospital/specializations"
                    element={
                      <AdminRouteGuard requiredWorkspace="hospital">
                        <SpecializationsPage />
                      </AdminRouteGuard>
                    }
                  />
                  <Route
                    path="/hospital/configuration"
                    element={
                      <AdminRouteGuard requiredWorkspace="hospital">
                        <HospitalConfigurationPage />
                      </AdminRouteGuard>
                    }
                  />
                  <Route
                    path="/hospital/audit-logs"
                    element={
                      <AdminRouteGuard requiredWorkspace="hospital">
                        <HospitalAuditLogsPage />
                      </AdminRouteGuard>
                    }
                  />
                  <Route
                    path="/hospital/doctors"
                    element={
                      <AdminRouteGuard requiredWorkspace="hospital">
                        <PlannedAdminModulePage
                          title="Doctors"
                          phase="Next Milestone"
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
                    path="/hospital/patients"
                    element={
                      <AdminRouteGuard requiredWorkspace="hospital">
                        <PlannedAdminModulePage
                          title="Patients"
                          phase="Next Milestone"
                          summary="View hospital-enrolled patient records and MRN assignments."
                          plannedCapabilities={[
                            "Inspect active hospital patient enrollments",
                            "Verify hospital-scoped MRN records",
                          ]}
                        />
                      </AdminRouteGuard>
                    }
                  />
                  <Route
                    path="/hospital/schedules"
                    element={
                      <AdminRouteGuard requiredWorkspace="hospital">
                        <PlannedAdminModulePage
                          title="Schedules"
                          phase="Next Milestone"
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
                    path="/hospital/appointments"
                    element={
                      <AdminRouteGuard requiredWorkspace="hospital">
                        <PlannedAdminModulePage
                          title="Appointments"
                          phase="Next Milestone"
                          summary="Monitor hospital appointment bookings and queue status."
                          plannedCapabilities={[
                            "Inspect scheduled and completed hospital appointments",
                            "Monitor cancellation and rescheduling activity",
                          ]}
                        />
                      </AdminRouteGuard>
                    }
                  />
                  <Route
                    path="/hospital/reports"
                    element={
                      <AdminRouteGuard requiredWorkspace="hospital">
                        <PlannedAdminModulePage
                          title="Reporting"
                          phase="Next Milestone"
                          summary="View aggregate booking trends, no-show rates, and utilization summaries."
                          plannedCapabilities={[
                            "View read-only appointment volume and utilization KPIs",
                            "Monitor department capacity without exposing clinical PHI or audit logs",
                          ]}
                        />
                      </AdminRouteGuard>
                    }
                  />
                </Route>

                {/* Legacy route redirects into HospitalAdmin workspace */}
                <Route
                  path="/departments"
                  element={<Navigate to="/hospital/departments" replace />}
                />
                <Route
                  path="/specializations"
                  element={<Navigate to="/hospital/specializations" replace />}
                />
                <Route
                  path="/configuration"
                  element={<Navigate to="/hospital/configuration" replace />}
                />
                <Route path="/doctors" element={<Navigate to="/hospital/doctors" replace />} />
                <Route path="/schedules" element={<Navigate to="/hospital/schedules" replace />} />
                <Route path="/reporting" element={<Navigate to="/hospital/reports" replace />} />

              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </BrowserRouter>
        </AdminAuthProvider>
      </QueryClientProvider>
    </MsalProvider>
  );
}

export default App;
