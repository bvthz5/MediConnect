import type { IPublicClientApplication } from "@azure/msal-browser";
import { MsalProvider } from "@azure/msal-react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { DoctorAuthProvider } from "./auth/DoctorAuthContext";
import { msalInstance } from "./auth/msalConfig";
import { useDoctorAuth } from "./auth/useDoctorAuth";
import { getStoredDoctorLocalToken } from "./lib/api";
import { DoctorActivatePage } from "./features/auth/DoctorActivatePage";
import { DoctorChangePasswordPage } from "./features/auth/DoctorChangePasswordPage";
import { DoctorForgotPasswordPage } from "./features/auth/DoctorForgotPasswordPage";
import { DoctorGoogleCallbackPage } from "./features/auth/DoctorGoogleCallbackPage";
import { DoctorLoginPage } from "./features/auth/DoctorLoginPage";
import { DoctorMfaPage } from "./features/auth/DoctorMfaPage";
import { DoctorResetPasswordPage } from "./features/auth/DoctorResetPasswordPage";
import { DoctorOverviewPage } from "./features/overview/DoctorOverviewPage";
import { PlannedDoctorModulePage } from "./features/planned/PlannedDoctorModulePage";
import { DoctorLayout } from "./layouts/DoctorLayout";
import { DoctorRouteGuard } from "./routes/DoctorRouteGuard";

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
          <BrowserRouter>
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
        </DoctorAuthProvider>
      </QueryClientProvider>
    </MsalProvider>
  );
}

export default App;
