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
import { PatientAiAssistantPage } from "./features/ai/PatientAiAssistantPage";
import { PatientAppointmentsPage } from "./features/appointments/PatientAppointmentsPage";
import { PatientDashboardPage } from "./features/dashboard/PatientDashboardPage";
import { PatientDoctorDetailPage } from "./features/doctors/PatientDoctorDetailPage";
import { PatientDoctorsPage } from "./features/doctors/PatientDoctorsPage";
import { PatientHospitalDetailPage } from "./features/hospitals/PatientHospitalDetailPage";
import { PatientHospitalsPage } from "./features/hospitals/PatientHospitalsPage";
import { PatientLandingPage } from "./features/landing/PatientLandingPage";
import { PatientHelpPage } from "./features/legal/PatientHelpPage";
import { PatientPrivacyPage } from "./features/legal/PatientPrivacyPage";
import { PatientTermsPage } from "./features/legal/PatientTermsPage";
import { PatientMedicalRecordsPage } from "./features/medical-records/PatientMedicalRecordsPage";
import { PatientNotificationsPage } from "./features/notifications/PatientNotificationsPage";
import { PatientOnboardingPage } from "./features/onboarding/PatientOnboardingPage";
import { PatientPrescriptionsPage } from "./features/prescriptions/PatientPrescriptionsPage";
import { PatientProfilePage } from "./features/profile/PatientProfilePage";
import { PatientSettingsPage } from "./features/settings/PatientSettingsPage";
import { PatientTelehealthPage } from "./features/telehealth/PatientTelehealthPage";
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
                      <PatientHospitalsPage />
                    </PatientRouteGuard>
                  }
                />
                <Route
                  path="/hospitals/:hospitalId"
                  element={
                    <PatientRouteGuard>
                      <PatientHospitalDetailPage />
                    </PatientRouteGuard>
                  }
                />
                <Route
                  path="/doctors"
                  element={
                    <PatientRouteGuard>
                      <PatientDoctorsPage />
                    </PatientRouteGuard>
                  }
                />
                <Route
                  path="/doctors/:doctorId"
                  element={
                    <PatientRouteGuard>
                      <PatientDoctorDetailPage />
                    </PatientRouteGuard>
                  }
                />
                <Route
                  path="/appointments"
                  element={
                    <PatientRouteGuard>
                      <PatientAppointmentsPage />
                    </PatientRouteGuard>
                  }
                />
                <Route
                  path="/telehealth"
                  element={
                    <PatientRouteGuard>
                      <PatientTelehealthPage />
                    </PatientRouteGuard>
                  }
                />
                <Route
                  path="/ai-assistant"
                  element={
                    <PatientRouteGuard>
                      <PatientAiAssistantPage />
                    </PatientRouteGuard>
                  }
                />
                <Route
                  path="/medical-records"
                  element={
                    <PatientRouteGuard>
                      <PatientMedicalRecordsPage />
                    </PatientRouteGuard>
                  }
                />
                <Route
                  path="/prescriptions"
                  element={
                    <PatientRouteGuard>
                      <PatientPrescriptionsPage />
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
