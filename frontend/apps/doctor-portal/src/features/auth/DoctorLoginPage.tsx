import { useSearchParams } from "react-router-dom";
import { useDoctorAuth } from "../../auth/useDoctorAuth";
import { DoctorBrandPanel } from "./DoctorBrandPanel";
import { DoctorLoginForm } from "./DoctorLoginForm";
import { DoctorLoginLayout } from "./DoctorLoginLayout";
import { DoctorLoginLoading } from "./DoctorLoginLoading";

/** Full-screen Doctor Login Page supporting MediConnect email/password and Microsoft Entra ID. */
export function DoctorLoginPage() {
  const [searchParams] = useSearchParams();
  const {
    status,
    errorMessage,
    isSigningIn,
    signIn,
    signInWithPassword,
    signOut,
    retryVerification,
  } = useDoctorAuth();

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
        errorMessage={errorMessage}
        isSigningIn={isSigningIn}
        infoBanner={infoBanner}
        onSignInWithPassword={signInWithPassword}
        onSignInWithEntra={signIn}
        onSignOut={signOut}
        onRetryVerification={retryVerification}
      />
    </DoctorLoginLayout>
  );
}
