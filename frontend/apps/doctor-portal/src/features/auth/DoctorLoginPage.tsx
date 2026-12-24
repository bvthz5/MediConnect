import { useSearchParams } from "react-router-dom";
import { useEffect, useState } from "react";
import { useDoctorAuth } from "../../auth/useDoctorAuth";
import { doctorApiClient } from "../../lib/api";
import { DoctorBrandPanel } from "./DoctorBrandPanel";
import { DoctorLoginForm } from "./DoctorLoginForm";
import { DoctorLoginLayout } from "./DoctorLoginLayout";
import { DoctorLoginLoading } from "./DoctorLoginLoading";

/** Full-screen Doctor Login Page supporting MediConnect email/password and Microsoft Entra ID. */
export function DoctorLoginPage() {
  const [searchParams] = useSearchParams();
  const [googleEnabled, setGoogleEnabled] = useState(false);
  const [googleLoading, setGoogleLoading] = useState(false);
  const [googleError, setGoogleError] = useState<string | null>(null);
  const {
    status,
    errorMessage,
    isSigningIn,
    signIn,
    signInWithPassword,
    signOut,
    retryVerification,
  } = useDoctorAuth();

  useEffect(() => {
    let active = true;
    if (typeof doctorApiClient?.getDoctorGoogleConfig !== "function") {
      return;
    }
    doctorApiClient
      .getDoctorGoogleConfig()
      .then((res) => {
        if (active) setGoogleEnabled(Boolean(res.enabled));
      })
      .catch(() => {
        if (active) setGoogleEnabled(false);
      });
    return () => {
      active = false;
    };
  }, []);

  const handleGoogleSignIn = async () => {
    setGoogleError(null);
    setGoogleLoading(true);
    try {
      const res = await doctorApiClient.getDoctorGoogleAuthorizeUrl();
      window.location.assign(res.authorize_url);
    } catch (err) {
      setGoogleError(err instanceof Error ? err.message : "Unable to start Google Sign-In.");
      setGoogleLoading(false);
    }
  };

  if (status === "loading" && !isSigningIn) {
    return <DoctorLoginLoading />;
  }

  const infoBanner =
    searchParams.get("activated") === "1"
      ? "Your Doctor Portal account is activated. Sign in with your email and new password."
      : searchParams.get("reset") === "1"
        ? "Your password has been reset. Sign in with your new password."
        : null;

  return (
    <DoctorLoginLayout brandPanel={<DoctorBrandPanel />}>
      <DoctorLoginForm
        status={status}
        errorMessage={googleError ?? errorMessage}
        isSigningIn={isSigningIn || googleLoading}
        infoBanner={infoBanner}
        googleEnabled={googleEnabled}
        onSignInWithPassword={signInWithPassword}
        onSignInWithGoogle={handleGoogleSignIn}
        onSignInWithEntra={signIn}
        onSignOut={signOut}
        onRetryVerification={retryVerification}
      />
    </DoctorLoginLayout>
  );
}
