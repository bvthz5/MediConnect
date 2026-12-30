import type { IPublicClientApplication } from "@azure/msal-browser";
import { MsalProvider } from "@azure/msal-react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { lazy, Suspense, useState } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { DoctorAuthProvider } from "./auth/DoctorAuthContext";
import { msalInstance } from "./auth/msalConfig";
import { useDoctorAuth } from "./auth/useDoctorAuth";
import { DoctorErrorBoundary } from "./components/DoctorErrorBoundary";
import { getStoredDoctorLocalToken } from "./lib/api";
import { DoctorActivatePage } from "./features/auth/DoctorActivatePage";
import { DoctorChangePasswordPage } from "./features/auth/DoctorChangePasswordPage";
import { DoctorForgotPasswordPage } from "./features/auth/DoctorForgotPasswordPage";
import { DoctorGoogleCallbackPage } from "./features/auth/DoctorGoogleCallbackPage";
import { DoctorLoginPage } from "./features/auth/DoctorLoginPage";
import { DoctorMfaPage } from "./features/auth/DoctorMfaPage";
import { DoctorResetPasswordPage } from "./features/auth/DoctorResetPasswordPage";
import { DoctorOverviewPage } from "./features/overview/DoctorOverviewPage";
import { DoctorLayout } from "./layouts/DoctorLayout";
import { DoctorRouteGuard } from "./routes/DoctorRouteGuard";

const DoctorAnalyticsPage = lazy(() =>
  import("./features/analytics/DoctorAnalyticsPage").then((m) => ({
    default: m.DoctorAnalyticsPage,
  })),
);
const DoctorMessagingPage = lazy(() =>
  import("./features/messaging/DoctorMessagingPage").then((m) => ({
    default: m.DoctorMessagingPage,
  })),
);
const DoctorAppointmentsPage = lazy(() =>
  import("./features/appointments/DoctorAppointmentsPage").then((m) => ({
    default: m.DoctorAppointmentsPage,
  })),
);
const DoctorConsultationsPage = lazy(() =>
  import("./features/consultations/DoctorConsultationsPage").then((m) => ({
    default: m.DoctorConsultationsPage,
  })),
);
const DoctorInvestigationsPage = lazy(() =>
  import("./features/investigations/DoctorInvestigationsPage").then((m) => ({
    default: m.DoctorInvestigationsPage,
  })),
);
const DoctorPatientsPage = lazy(() =>
  import("./features/patients/DoctorPatientsPage").then((m) => ({
    default: m.DoctorPatientsPage,
  })),
);
const DoctorPrescriptionsPage = lazy(() =>
  import("./features/prescriptions/DoctorPrescriptionsPage").then((m) => ({
    default: m.DoctorPrescriptionsPage,
  })),
);
const DoctorProfilePage = lazy(() =>
  import("./features/profile/DoctorProfilePage").then((m) => ({
    default: m.DoctorProfilePage,
  })),
);
const DoctorSettingsPage = lazy(() =>
  import("./features/settings/DoctorSettingsPage").then((m) => ({
    default: m.DoctorSettingsPage,
  })),
);
const DoctorSchedulePage = lazy(() =>
  import("./features/schedule/DoctorSchedulePage").then((m) => ({
    default: m.DoctorSchedulePage,
  })),
);
const DoctorTelehealthPage = lazy(() =>
  import("./features/telehealth/DoctorTelehealthPage").then((m) => ({
    default: m.DoctorTelehealthPage,
  })),
);

function RouteLoadingFallback() {
  return (
    <div
      role="status"
      aria-live="polite"
      className="rounded-xl border border-[#E2E8EB] bg-white p-8 text-center text-sm text-[#526575]"
    >
      Loading clinical module...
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

function DoctorLoginRoute() {
  const { status } = useDoctorAuth();
  if (status === "password_change_required") {
    return <Navigate to="/auth/change-password" replace />;
  }
  if (status === "mfa_required" && getStoredDoctorLocalToken()) {
    return <Navigate to="/auth/mfa" replace />;
  }
  if (status === "authorized") {
    return <Navigate to="/" replace />;
  }
  return <DoctorLoginPage />;
}

function DoctorChangePasswordRoute() {
  const { status } = useDoctorAuth();
  if (status !== "password_change_required" && status !== "authorized") {
    return <Navigate to="/login" replace />;
  }
  return <DoctorChangePasswordPage />;
}

export interface AppProps {
  msal?: IPublicClientApplication;
}

export function App({ msal = msalInstance }: AppProps) {
  const [queryClient] = useState(createQueryClient);

  return (
    <MsalProvider instance={msal}>
      <QueryClientProvider client={queryClient}>
        <DoctorAuthProvider>
          <DoctorErrorBoundary>
            <BrowserRouter>
              <Suspense fallback={<RouteLoadingFallback />}>
                <Routes>
              <Route path="/login" element={<DoctorLoginRoute />} />
              <Route path="/auth/activate" element={<DoctorActivatePage />} />
              <Route path="/auth/google/callback" element={<DoctorGoogleCallbackPage />} />
              <Route path="/auth/mfa" element={<DoctorMfaPage />} />
              <Route path="/auth/forgot-password" element={<DoctorForgotPasswordPage />} />
              <Route path="/auth/reset-password" element={<DoctorResetPasswordPage />} />
              <Route path="/auth/change-password" element={<DoctorChangePasswordRoute />} />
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
                      <DoctorSchedulePage />
                    </DoctorRouteGuard>
                  }
                />
                <Route
                  path="/appointments"
                  element={
                    <DoctorRouteGuard>
                      <DoctorAppointmentsPage />
                    </DoctorRouteGuard>
                  }
                />
                <Route
                  path="/patients"
                  element={
                    <DoctorRouteGuard>
                      <DoctorPatientsPage />
                    </DoctorRouteGuard>
                  }
                />
                <Route
                  path="/consultations"
                  element={
                    <DoctorRouteGuard>
                      <DoctorConsultationsPage />
                    </DoctorRouteGuard>
                  }
                />
                <Route
                  path="/prescriptions"
                  element={
                    <DoctorRouteGuard>
                      <DoctorPrescriptionsPage />
                    </DoctorRouteGuard>
                  }
                />
                <Route
                  path="/investigations"
                  element={
                    <DoctorRouteGuard>
                      <DoctorInvestigationsPage />
                    </DoctorRouteGuard>
                  }
                />
                <Route
                  path="/analytics"
                  element={
                    <DoctorRouteGuard>
                      <DoctorAnalyticsPage />
                    </DoctorRouteGuard>
                  }
                />
                <Route
                  path="/messages"
                  element={
                    <DoctorRouteGuard>
                      <DoctorMessagingPage />
                    </DoctorRouteGuard>
                  }
                />
                <Route
                  path="/telehealth"
                  element={
                    <DoctorRouteGuard>
                      <DoctorTelehealthPage />
                    </DoctorRouteGuard>
                  }
                />
                <Route
                  path="/profile"
                  element={
                    <DoctorRouteGuard>
                      <DoctorProfilePage />
                    </DoctorRouteGuard>
                  }
                />
                <Route
                  path="/settings"
                  element={
                    <DoctorRouteGuard>
                      <DoctorSettingsPage />
                    </DoctorRouteGuard>
                  }
                />
                <Route path="*" element={<Navigate to="/" replace />} />
              </Route>
                </Routes>
              </Suspense>
            </BrowserRouter>
          </DoctorErrorBoundary>
        </DoctorAuthProvider>
      </QueryClientProvider>
    </MsalProvider>
  );
}

export default App;
