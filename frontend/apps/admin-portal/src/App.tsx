import type { IPublicClientApplication } from "@azure/msal-browser";
import { MsalProvider } from "@azure/msal-react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { lazy, Suspense, useState } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AdminAuthProvider } from "./auth/AdminAuthContext";
import { msalInstance } from "./auth/msalConfig";
import { AdminLoginPage } from "./features/auth/AdminLoginPage";
import { WorkspaceSelectionPage } from "./features/auth/WorkspaceSelectionPage";
import { HospitalAdminLayout } from "./layouts/HospitalAdminLayout";
import { PlatformAdminLayout } from "./layouts/PlatformAdminLayout";
import { AdminRouteGuard } from "./routes/AdminRouteGuard";

const InvitationAcceptancePage = lazy(() =>
  import("./features/auth/InvitationAcceptancePage").then((m) => ({
    default: m.InvitationAcceptancePage,
  })),
);
const HospitalAdminActivatePage = lazy(() =>
  import("./features/auth/HospitalAdminActivatePage").then((m) => ({
    default: m.HospitalAdminActivatePage,
  })),
);
const HospitalAdminForgotPasswordPage = lazy(() =>
  import("./features/auth/HospitalAdminForgotPasswordPage").then((m) => ({
    default: m.HospitalAdminForgotPasswordPage,
  })),
);
const HospitalAdminResetPasswordPage = lazy(() =>
  import("./features/auth/HospitalAdminResetPasswordPage").then((m) => ({
    default: m.HospitalAdminResetPasswordPage,
  })),
);
const GoogleOAuthCallbackPage = lazy(() =>
  import("./features/auth/GoogleOAuthCallbackPage").then((m) => ({
    default: m.GoogleOAuthCallbackPage,
  })),
);

// SuperAdmin Platform Control Plane — lazy-loaded pages
const PlatformDashboardPage = lazy(() =>
  import("./features/platform/PlatformDashboardPage").then((m) => ({
    default: m.PlatformDashboardPage,
  })),
);
const PlatformHospitalsPage = lazy(() =>
  import("./features/platform/PlatformHospitalsPage").then((m) => ({
    default: m.PlatformHospitalsPage,
  })),
);
const PlatformHospitalDetailPage = lazy(() =>
  import("./features/platform/PlatformHospitalDetailPage").then((m) => ({
    default: m.PlatformHospitalDetailPage,
  })),
);
const PlatformPeopleAccessPage = lazy(() =>
  import("./features/platform/PlatformPeopleAccessPage").then((m) => ({
    default: m.PlatformPeopleAccessPage,
  })),
);
const PlatformClinicalDirectoryPage = lazy(() =>
  import("./features/platform/PlatformClinicalDirectoryPage").then((m) => ({
    default: m.PlatformClinicalDirectoryPage,
  })),
);
const PlatformReportsPage = lazy(() =>
  import("./features/platform/PlatformReportsPage").then((m) => ({
    default: m.PlatformReportsPage,
  })),
);
const PlatformRolesPage = lazy(() =>
  import("./features/platform/PlatformRolesPage").then((m) => ({
    default: m.PlatformRolesPage,
  })),
);
const PlatformAuditLogsPage = lazy(() =>
  import("./features/platform/PlatformAuditLogsPage").then((m) => ({
    default: m.PlatformAuditLogsPage,
  })),
);
const PlatformSystemHealthPage = lazy(() =>
  import("./features/platform/PlatformSystemHealthPage").then((m) => ({
    default: m.PlatformSystemHealthPage,
  })),
);

// HospitalAdmin Operations Workspace — lazy-loaded pages
const AdminOverviewPage = lazy(() =>
  import("./features/overview/AdminOverviewPage").then((m) => ({
    default: m.AdminOverviewPage,
  })),
);
const DepartmentsPage = lazy(() =>
  import("./features/master-data/DepartmentsPage").then((m) => ({
    default: m.DepartmentsPage,
  })),
);
const HospitalDoctorsPage = lazy(() =>
  import("./features/hospital/HospitalDoctorsPage").then((m) => ({
    default: m.HospitalDoctorsPage,
  })),
);
const HospitalCredentialsPage = lazy(() =>
  import("./features/hospital/HospitalCredentialsPage").then((m) => ({
    default: m.HospitalCredentialsPage,
  })),
);
const HospitalStaffAccessPage = lazy(() =>
  import("./features/hospital/HospitalStaffAccessPage").then((m) => ({
    default: m.HospitalStaffAccessPage,
  })),
);
const SpecializationsPage = lazy(() =>
  import("./features/master-data/SpecializationsPage").then((m) => ({
    default: m.SpecializationsPage,
  })),
);
const HospitalSchedulesPage = lazy(() =>
  import("./features/hospital/HospitalSchedulesPage").then((m) => ({
    default: m.HospitalSchedulesPage,
  })),
);
const HospitalAppointmentsPage = lazy(() =>
  import("./features/hospital/HospitalAppointmentsPage").then((m) => ({
    default: m.HospitalAppointmentsPage,
  })),
);
const HospitalPatientsPage = lazy(() =>
  import("./features/hospital/HospitalPatientsPage").then((m) => ({
    default: m.HospitalPatientsPage,
  })),
);
const HospitalWaitingListPage = lazy(() =>
  import("./features/hospital/HospitalWaitingListPage").then((m) => ({
    default: m.HospitalWaitingListPage,
  })),
);
const HospitalProfilePage = lazy(() =>
  import("./features/hospital/HospitalProfilePage").then((m) => ({
    default: m.HospitalProfilePage,
  })),
);
const HospitalReportsPage = lazy(() =>
  import("./features/hospital/HospitalReportsPage").then((m) => ({
    default: m.HospitalReportsPage,
  })),
);
const HospitalConfigurationPage = lazy(() =>
  import("./features/configuration/HospitalConfigurationPage").then((m) => ({
    default: m.HospitalConfigurationPage,
  })),
);
const HospitalAuditLogsPage = lazy(() =>
  import("./features/master-data/HospitalAuditLogsPage").then((m) => ({
    default: m.HospitalAuditLogsPage,
  })),
);

function RouteLoadingFallback() {
  return (
    <div
      role="status"
      aria-label="Loading workspace module"
      className="flex min-h-[240px] items-center justify-center p-8"
    >
      <div className="flex items-center gap-3 rounded-lg border border-slate-200 bg-white px-4 py-2.5 text-xs font-medium text-slate-600 shadow-sm">
        <span
          aria-hidden="true"
          className="h-3.5 w-3.5 animate-spin rounded-full border-2 border-teal-600 border-t-transparent motion-reduce:animate-none"
        />
        Loading module...
      </div>
    </div>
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
        <AdminAuthProvider>
          <BrowserRouter>
            <Suspense fallback={<RouteLoadingFallback />}>
              <Routes>
                <Route path="/login" element={<AdminLoginPage />} />
                <Route path="/activate-admin" element={<HospitalAdminActivatePage />} />
                <Route path="/forgot-password" element={<HospitalAdminForgotPasswordPage />} />
                <Route path="/reset-password" element={<HospitalAdminResetPasswordPage />} />
                <Route path="/auth/google/callback" element={<GoogleOAuthCallbackPage />} />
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

                {/* HospitalAdmin Operations Workspace (13 Sections) */}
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
                    path="/hospital/doctors"
                    element={
                      <AdminRouteGuard requiredWorkspace="hospital">
                        <HospitalDoctorsPage />
                      </AdminRouteGuard>
                    }
                  />
                  <Route
                    path="/hospital/staff"
                    element={
                      <AdminRouteGuard requiredWorkspace="hospital">
                        <HospitalStaffAccessPage />
                      </AdminRouteGuard>
                    }
                  />
                  <Route
                    path="/hospital/credentials"
                    element={
                      <AdminRouteGuard requiredWorkspace="hospital">
                        <HospitalCredentialsPage />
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
                    path="/hospital/schedules"
                    element={
                      <AdminRouteGuard requiredWorkspace="hospital">
                        <HospitalSchedulesPage />
                      </AdminRouteGuard>
                    }
                  />
                  <Route
                    path="/hospital/appointments"
                    element={
                      <AdminRouteGuard requiredWorkspace="hospital">
                        <HospitalAppointmentsPage />
                      </AdminRouteGuard>
                    }
                  />
                  <Route
                    path="/hospital/patients"
                    element={
                      <AdminRouteGuard requiredWorkspace="hospital">
                        <HospitalPatientsPage />
                      </AdminRouteGuard>
                    }
                  />
                  <Route
                    path="/hospital/waiting-list"
                    element={
                      <AdminRouteGuard requiredWorkspace="hospital">
                        <HospitalWaitingListPage />
                      </AdminRouteGuard>
                    }
                  />
                  <Route
                    path="/hospital/profile"
                    element={
                      <AdminRouteGuard requiredWorkspace="hospital">
                        <HospitalProfilePage />
                      </AdminRouteGuard>
                    }
                  />
                  <Route
                    path="/hospital/reports"
                    element={
                      <AdminRouteGuard requiredWorkspace="hospital">
                        <HospitalReportsPage />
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
            </Suspense>
          </BrowserRouter>
        </AdminAuthProvider>
      </QueryClientProvider>
    </MsalProvider>
  );
}

export default App;
