import { useDoctorAuth } from "../../auth/useDoctorAuth";
import { DoctorBrandPanel } from "./DoctorBrandPanel";
import { DoctorLoginForm } from "./DoctorLoginForm";
import { DoctorLoginLayout } from "./DoctorLoginLayout";
import { DoctorLoginLoading } from "./DoctorLoginLoading";

/** Full-screen Doctor Login Page integrating Microsoft Entra ID and FastAPI verification. */
export function DoctorLoginPage() {
  const { status, errorMessage, isSigningIn, signIn, signOut, retryVerification } =
    useDoctorAuth();

  if (status === "loading" && !isSigningIn) {
    return <DoctorLoginLoading />;
  }

  return (
    <DoctorLoginLayout brandPanel={<DoctorBrandPanel />}>
      <DoctorLoginForm
        status={status}
        errorMessage={errorMessage}
        isSigningIn={isSigningIn}
        onSignIn={signIn}
        onSignOut={signOut}
        onRetryVerification={retryVerification}
      />
    </DoctorLoginLayout>
  );
}
