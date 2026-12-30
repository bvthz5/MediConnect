import { type IPublicClientApplication } from "@azure/msal-browser";
import { MsalProvider } from "@azure/msal-react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { PatientAuthProvider } from "./auth/PatientAuthContext";
import { msalInstance } from "./auth/msalConfig";
import { PatientForgotPasswordPage } from "./features/auth/PatientForgotPasswordPage";
import { PatientGoogleCallbackPage } from "./features/auth/PatientGoogleCallbackPage";
import { PatientLoginPage } from "./features/auth/PatientLoginPage";
import { PatientRegisterPage } from "./features/auth/PatientRegisterPage";
import { PatientResetPasswordPage } from "./features/auth/PatientResetPasswordPage";
import { PatientVerifyEmailPage } from "./features/auth/PatientVerifyEmailPage";
import { PatientDashboardPage } from "./features/dashboard/PatientDashboardPage";
import { PatientLandingPage } from "./features/landing/PatientLandingPage";
import { PatientHelpPage } from "./features/legal/PatientHelpPage";
import { PatientPrivacyPage } from "./features/legal/PatientPrivacyPage";
import { PatientTermsPage } from "./features/legal/PatientTermsPage";
import { PatientNotificationsPage } from "./features/notifications/PatientNotificationsPage";
import { PatientOnboardingPage } from "./features/onboarding/PatientOnboardingPage";
import { PlannedFeaturePage } from "./features/planned/PlannedFeaturePage";
import { PatientProfilePage } from "./features/profile/PatientProfilePage";
import { PatientSettingsPage } from "./features/settings/PatientSettingsPage";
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
        <PatientAuthProvider>
          <BrowserRouter>
            <Routes>
              {/* Public Landing, Support & Legal */}
              <Route path="/" element={<PatientLandingPage />} />
              <Route path="/help" element={<PatientHelpPage />} />
              <Route path="/privacy" element={<PatientPrivacyPage />} />
              <Route path="/terms" element={<PatientTermsPage />} />

              {/* Authentication */}
              <Route path="/login" element={<PatientLoginPage />} />
              <Route path="/register" element={<PatientRegisterPage />} />
              <Route path="/verify-email" element={<PatientVerifyEmailPage />} />
              <Route path="/forgot-password" element={<PatientForgotPasswordPage />} />
              <Route path="/reset-password" element={<PatientResetPasswordPage />} />
              <Route path="/auth/google/callback" element={<PatientGoogleCallbackPage />} />

              {/* Onboarding Wizard */}
              <Route
                path="/onboarding"
                element={
                  <PatientRouteGuard allowIncompleteOnboarding>
                    <PatientOnboardingPage />
                  </PatientRouteGuard>
                }
              />

              {/* Protected Patient Dashboard Shell */}
              <Route element={<PatientLayout />}>
                <Route
                  path="/dashboard"
                  element={
                    <PatientRouteGuard>
                      <PatientDashboardPage />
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
                <Route
                  path="/profile/edit"
                  element={
                    <PatientRouteGuard>
                      <PatientProfilePage />
                    </PatientRouteGuard>
                  }
                />
                <Route
                  path="/notifications"
                  element={
                    <PatientRouteGuard>
                      <PatientNotificationsPage />
                    </PatientRouteGuard>
                  }
                />
                <Route
                  path="/settings"
                  element={
                    <PatientRouteGuard>
                      <PatientSettingsPage />
                    </PatientRouteGuard>
                  }
                />
                <Route
                  path="/hospitals"
                  element={
                    <PatientRouteGuard>
                      <PlannedFeaturePage
                        title="Participating Hospitals"
                        summary="Browse active MediConnect hospitals, departments, and available clinical services."
                      />
                    </PatientRouteGuard>
                  }
                />
                <Route
                  path="/doctors"
                  element={
                    <PatientRouteGuard>
                      <PlannedFeaturePage
                        title="Find a Doctor"
                        summary="Search doctors by hospital, department, and specialization."
                      />
                    </PatientRouteGuard>
                  }
                />
                <Route
                  path="/appointments"
                  element={
                    <PatientRouteGuard>
                      <PlannedFeaturePage
                        title="My Appointments"
                        summary="View, book, and manage your outpatient hospital visits."
                      />
                    </PatientRouteGuard>
                  }
                />
                <Route
                  path="/medical-records"
                  element={
                    <PatientRouteGuard>
                      <PlannedFeaturePage
                        title="Health Records"
                        summary="View your authorized consultation summaries and clinical documents."
                      />
                    </PatientRouteGuard>
                  }
                />
                <Route
                  path="/prescriptions"
                  element={
                    <PatientRouteGuard>
                      <PlannedFeaturePage
                        title="Prescriptions"
                        summary="View doctor-issued electronic prescriptions and medication instructions."
                      />
                    </PatientRouteGuard>
                  }
                />
              </Route>

              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </BrowserRouter>
        </PatientAuthProvider>
      </QueryClientProvider>
    </MsalProvider>
  );
}

export default App;
