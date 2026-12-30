import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { usePatientAuth } from "../../auth/PatientAuthContext";
import { FadeUp, SuccessCheck } from "../../components/Motion";
import { BrandMark } from "../../components/ui/BrandMark";
import { ArrowLeftIcon, ArrowRightIcon } from "../../components/ui/Icons";
import { Alert, Button, ProgressIndicator } from "../../components/ui/Primitives";
import { patientApiClient } from "../../lib/api";

const STEPS = [
  {
    title: "Personal information",
    subtitle: "Tell us a few basic details so your patient profile is accurate.",
  },
  {
    title: "Contact information",
    subtitle: "Add your address details so participating hospitals can reach you when necessary.",
  },
  {
    title: "Emergency contact",
    subtitle: "Optional: Add someone hospitals can contact in an emergency.",
  },
  {
    title: "Preferences & consents",
    subtitle: "Review the privacy notice and choose how you would like to receive reminders.",
  },
  {
    title: "Review & finish",
    subtitle: "Confirm your details below. You can update them anytime from your profile.",
  },
] as const;

const INPUT_CLASS =
  "mt-1.5 block min-h-[44px] w-full rounded-xl border border-[#D4DFE5] bg-white px-3.5 py-2.5 text-sm text-[#12304A] shadow-2xs transition focus:border-[#087F75] focus:outline-none focus:ring-2 focus:ring-[#087F75]/20";

export function PatientOnboardingPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { profile, principal, refreshSession, signOut } = usePatientAuth();

  const [step, setStep] = useState(0);
  const [completed, setCompleted] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [firstName, setFirstName] = useState("");
  const [lastName, setLastName] = useState("");
  const [dateOfBirth, setDateOfBirth] = useState("");
  const [phone, setPhone] = useState("");
  const [gender, setGender] = useState("");
  const [preferredLanguage, setPreferredLanguage] = useState("English");

  const [addressLine1, setAddressLine1] = useState("");
  const [addressLine2, setAddressLine2] = useState("");
  const [city, setCity] = useState("");
  const [district, setDistrict] = useState("");
  const [stateName, setStateName] = useState("");
  const [postalCode, setPostalCode] = useState("");
  const [country, setCountry] = useState("India");

  const [emergencyName, setEmergencyName] = useState("");
  const [emergencyRelation, setEmergencyRelation] = useState("");
  const [emergencyPhone, setEmergencyPhone] = useState("");

  const [privacyAccepted, setPrivacyAccepted] = useState(true);
  const [emailConsent, setEmailConsent] = useState(true);
  const [smsConsent, setSmsConsent] = useState(false);

  useEffect(() => {
    if (profile) {
      setFirstName((prev) => prev || profile.first_name || "");
      setLastName((prev) => prev || (profile.last_name === "-" ? "" : profile.last_name || ""));
      setDateOfBirth((prev) => prev || profile.date_of_birth || "");
      setPhone((prev) => prev || profile.phone || "");
      setGender((prev) => prev || profile.gender || "");
      setPreferredLanguage((prev) => prev || profile.preferred_language || "English");
      setAddressLine1((prev) => prev || profile.address_line1 || "");
      setAddressLine2((prev) => prev || profile.address_line2 || "");
      setCity((prev) => prev || profile.city || "");
      setDistrict((prev) => prev || profile.district || "");
      setStateName((prev) => prev || profile.state || "");
      setPostalCode((prev) => prev || profile.postal_code || "");
      setCountry((prev) => prev || profile.country || "India");
      setEmergencyName((prev) => prev || profile.emergency_contact_name || "");
      setEmergencyRelation((prev) => prev || profile.emergency_contact_relationship || "");
      setEmergencyPhone((prev) => prev || profile.emergency_contact_phone || "");
    }
  }, [profile]);

  const onboardingMutation = useMutation({
    mutationFn: () =>
      patientApiClient.completePatientOnboarding({
        first_name: firstName.trim(),
        last_name: lastName.trim(),
        date_of_birth: dateOfBirth,
        phone: phone.trim(),
        gender: gender.trim() || null,
        preferred_language: preferredLanguage.trim() || null,
        address_line1: addressLine1.trim() || null,
        address_line2: addressLine2.trim() || null,
        city: city.trim() || null,
        district: district.trim() || null,
        state: stateName.trim() || null,
        postal_code: postalCode.trim() || null,
        country: country.trim() || "India",
        emergency_contact_name: emergencyName.trim() || null,
        emergency_contact_relationship: emergencyRelation.trim() || null,
        emergency_contact_phone: emergencyPhone.trim() || null,
        privacy_notice_accepted: privacyAccepted,
        sms_reminders_consent: smsConsent,
        email_reminders_consent: emailConsent,
      }),
    onSuccess: async (updated) => {
      setError(null);
      queryClient.setQueryData(["patient-profile", principal?.user_id ?? "none"], updated);
      await refreshSession();
      setCompleted(true);
    },
    onError: (err) => {
      setError(err instanceof Error ? err.message : "Unable to save your profile details.");
    },
  });

  const handleNext = () => {
    setError(null);
    if (step === 0) {
      if (!firstName.trim() || !lastName.trim()) {
        setError("Please enter both your first name and last name.");
        return;
      }
      if (!dateOfBirth) {
        setError("Please enter your date of birth.");
        return;
      }
      if (new Date(`${dateOfBirth}T00:00:00Z`) > new Date()) {
        setError("Date of birth cannot be in the future.");
        return;
      }
      if (phone.trim().length < 7) {
        setError("Please enter a valid mobile number.");
        return;
      }
    }
    if (step === 3 && !privacyAccepted) {
      setError("Please acknowledge the MediConnect Privacy Policy to continue.");
      return;
    }
    if (step === 4) {
      onboardingMutation.mutate();
      return;
    }
    setStep((prev) => Math.min(prev + 1, STEPS.length - 1));
  };

  if (completed) {
    return (
      <div className="flex min-h-screen flex-col items-center justify-center bg-[#F5F8FA] px-4 py-12">
        <div className="mb-6">
          <BrandMark to="/" subtitle="Patient Portal" compact />
        </div>
        <FadeUp className="w-full max-w-md rounded-2xl border border-[#E2E8EB] bg-white p-8 text-center shadow-xs">
          <SuccessCheck label="Profile setup complete" />
          <h1 className="mt-5 text-2xl font-bold tracking-tight text-[#12304A]">
            Your profile is ready
          </h1>
          <p className="mt-2 text-sm leading-relaxed text-[#526575]">
            Welcome to MediConnect. You can review or update your details and preferences anytime
            from your account.
          </p>
          <Button
            onClick={() => navigate("/dashboard", { replace: true })}
            className="mt-6 w-full"
          >
            Go to your dashboard
            <ArrowRightIcon className="h-4 w-4" />
          </Button>
        </FadeUp>
      </div>
    );
  }

  const currentStep = STEPS[step] ?? STEPS[0];
  const progressPct = Math.round(((step + 1) / STEPS.length) * 100);

  return (
    <div className="min-h-screen bg-[#F5F8FA] text-[#12304A]">
      <header className="border-b border-[#E2E8EB] bg-white">
        <div className="mx-auto flex h-16 max-w-3xl items-center justify-between px-4 sm:px-6">
          <BrandMark to="/" subtitle="Patient Portal" compact />
          <button
            type="button"
            onClick={() => void signOut()}
            className="rounded-lg px-3 py-1.5 text-xs font-medium text-[#526575] hover:bg-[#F5F8FA] hover:text-[#12304A]"
          >
            Sign out
          </button>
        </div>
      </header>

      <main className="mx-auto max-w-2xl px-4 py-8 sm:px-6 sm:py-10">
        <div className="space-y-6">
          <div className="flex flex-col justify-between gap-2 sm:flex-row sm:items-end">
            <div>
              <p className="text-xs font-semibold uppercase tracking-wider text-[#087F75]">
                Complete your profile
              </p>
              <h1 className="mt-1 text-2xl font-bold tracking-tight text-[#12304A]">
                {currentStep.title}
              </h1>
            </div>
            <span className="self-start rounded-full bg-[#EAF7F5] px-3 py-1 text-xs font-semibold text-[#087F75] sm:self-auto">
              Step {step + 1} of {STEPS.length}
            </span>
          </div>

          <ProgressIndicator value={progressPct} label="Profile setup progress" />

          <FadeUp
            key={step}
            className="rounded-2xl border border-[#E2E8EB] bg-white p-6 shadow-xs sm:p-8"
          >
            <p className="mb-6 text-sm leading-relaxed text-[#526575]">{currentStep.subtitle}</p>

            {error && (
              <Alert tone="error" className="mb-5">
                {error}
              </Alert>
            )}

            {step === 0 && (
              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <label htmlFor="ob-first" className="block text-sm font-medium text-[#12304A]">
                    First name <span className="text-[#C43C45]">*</span>
                  </label>
                  <input
                    id="ob-first"
                    type="text"
                    autoComplete="given-name"
                    value={firstName}
                    onChange={(e) => setFirstName(e.target.value)}
                    className={INPUT_CLASS}
                  />
                </div>
                <div>
                  <label htmlFor="ob-last" className="block text-sm font-medium text-[#12304A]">
                    Last name <span className="text-[#C43C45]">*</span>
                  </label>
                  <input
                    id="ob-last"
                    type="text"
                    autoComplete="family-name"
                    value={lastName}
                    onChange={(e) => setLastName(e.target.value)}
                    className={INPUT_CLASS}
                  />
                </div>
                <div>
                  <label htmlFor="ob-dob" className="block text-sm font-medium text-[#12304A]">
                    Date of birth <span className="text-[#C43C45]">*</span>
                  </label>
                  <input
                    id="ob-dob"
                    type="date"
                    value={dateOfBirth}
                    onChange={(e) => setDateOfBirth(e.target.value)}
                    className={INPUT_CLASS}
                  />
                </div>
                <div>
                  <label htmlFor="ob-phone" className="block text-sm font-medium text-[#12304A]">
                    Mobile number <span className="text-[#C43C45]">*</span>
                  </label>
                  <input
                    id="ob-phone"
                    type="tel"
                    autoComplete="tel"
                    placeholder="+91 98765 43210"
                    value={phone}
                    onChange={(e) => setPhone(e.target.value)}
                    className={INPUT_CLASS}
                  />
                </div>
                <div>
                  <label htmlFor="ob-gender" className="block text-sm font-medium text-[#12304A]">
                    Gender (optional)
                  </label>
                  <select
                    id="ob-gender"
                    value={gender}
                    onChange={(e) => setGender(e.target.value)}
                    className={INPUT_CLASS}
                  >
                    <option value="">Prefer not to say</option>
                    <option value="Female">Female</option>
                    <option value="Male">Male</option>
                    <option value="Other">Other</option>
                  </select>
                </div>
                <div>
                  <label htmlFor="ob-lang" className="block text-sm font-medium text-[#12304A]">
                    Preferred language
                  </label>
                  <input
                    id="ob-lang"
                    type="text"
                    value={preferredLanguage}
                    onChange={(e) => setPreferredLanguage(e.target.value)}
                    className={INPUT_CLASS}
                  />
                </div>
              </div>
            )}

            {step === 1 && (
              <div className="space-y-4">
                <div className="rounded-xl border border-[#E2E8EB] bg-[#F5F8FA] px-4 py-3 text-xs text-[#526575]">
                  Verified email:{" "}
                  <span className="font-semibold text-[#12304A]">{principal?.email ?? "—"}</span>
                </div>
                <div className="grid gap-4 sm:grid-cols-2">
                  <div className="sm:col-span-2">
                    <label htmlFor="ob-addr1" className="block text-sm font-medium text-[#12304A]">
                      Address line 1 (optional)
                    </label>
                    <input
                      id="ob-addr1"
                      type="text"
                      autoComplete="address-line1"
                      value={addressLine1}
                      onChange={(e) => setAddressLine1(e.target.value)}
                      className={INPUT_CLASS}
                    />
                  </div>
                  <div className="sm:col-span-2">
                    <label htmlFor="ob-addr2" className="block text-sm font-medium text-[#12304A]">
                      Address line 2 (optional)
                    </label>
                    <input
                      id="ob-addr2"
                      type="text"
                      autoComplete="address-line2"
                      value={addressLine2}
                      onChange={(e) => setAddressLine2(e.target.value)}
                      className={INPUT_CLASS}
                    />
                  </div>
                  <div>
                    <label htmlFor="ob-city" className="block text-sm font-medium text-[#12304A]">
                      City
                    </label>
                    <input
                      id="ob-city"
                      type="text"
                      autoComplete="address-level2"
                      value={city}
                      onChange={(e) => setCity(e.target.value)}
                      className={INPUT_CLASS}
                    />
                  </div>
                  <div>
                    <label htmlFor="ob-district" className="block text-sm font-medium text-[#12304A]">
                      District
                    </label>
                    <input
                      id="ob-district"
                      type="text"
                      value={district}
                      onChange={(e) => setDistrict(e.target.value)}
                      className={INPUT_CLASS}
                    />
                  </div>
                  <div>
                    <label htmlFor="ob-state" className="block text-sm font-medium text-[#12304A]">
                      State
                    </label>
                    <input
                      id="ob-state"
                      type="text"
                      autoComplete="address-level1"
                      value={stateName}
                      onChange={(e) => setStateName(e.target.value)}
                      className={INPUT_CLASS}
                    />
                  </div>
                  <div>
                    <label htmlFor="ob-postal" className="block text-sm font-medium text-[#12304A]">
                      Postal / PIN code
                    </label>
                    <input
                      id="ob-postal"
                      type="text"
                      autoComplete="postal-code"
                      value={postalCode}
                      onChange={(e) => setPostalCode(e.target.value)}
                      className={INPUT_CLASS}
                    />
                  </div>
                  <div className="sm:col-span-2">
                    <label htmlFor="ob-country" className="block text-sm font-medium text-[#12304A]">
                      Country
                    </label>
                    <input
                      id="ob-country"
                      type="text"
                      autoComplete="country-name"
                      value={country}
                      onChange={(e) => setCountry(e.target.value)}
                      className={INPUT_CLASS}
                    />
                  </div>
                </div>
              </div>
            )}

            {step === 2 && (
              <div className="grid gap-4 sm:grid-cols-2">
                <div className="sm:col-span-2">
                  <label htmlFor="ob-em-name" className="block text-sm font-medium text-[#12304A]">
                    Contact name
                  </label>
                  <input
                    id="ob-em-name"
                    type="text"
                    placeholder="Full name"
                    value={emergencyName}
                    onChange={(e) => setEmergencyName(e.target.value)}
                    className={INPUT_CLASS}
                  />
                </div>
                <div>
                  <label htmlFor="ob-em-rel" className="block text-sm font-medium text-[#12304A]">
                    Relationship
                  </label>
                  <input
                    id="ob-em-rel"
                    type="text"
                    placeholder="Spouse, Parent, Sibling..."
                    value={emergencyRelation}
                    onChange={(e) => setEmergencyRelation(e.target.value)}
                    className={INPUT_CLASS}
                  />
                </div>
                <div>
                  <label htmlFor="ob-em-phone" className="block text-sm font-medium text-[#12304A]">
                    Phone number
                  </label>
                  <input
                    id="ob-em-phone"
                    type="tel"
                    placeholder="+91 98765 43210"
                    value={emergencyPhone}
                    onChange={(e) => setEmergencyPhone(e.target.value)}
                    className={INPUT_CLASS}
                  />
                </div>
              </div>
            )}

            {step === 3 && (
              <div className="space-y-5">
                <div className="rounded-xl border border-[#E2E8EB] bg-[#F5F8FA] p-4">
                  <p className="text-xs font-semibold uppercase tracking-wider text-[#12304A]">
                    Required acknowledgement
                  </p>
                  <label className="mt-3 flex items-start gap-3 text-sm font-medium text-[#12304A]">
                    <input
                      type="checkbox"
                      checked={privacyAccepted}
                      onChange={(e) => setPrivacyAccepted(e.target.checked)}
                      className="mt-1 h-4 w-4 rounded border-[#D4DFE5] text-[#087F75] focus:ring-[#087F75]"
                    />
                    <span>
                      I acknowledge the MediConnect{" "}
                      <Link
                        to="/privacy"
                        target="_blank"
                        rel="noreferrer"
                        className="font-semibold text-[#087F75] underline"
                      >
                        Privacy Policy (v1.0)
                      </Link>
                      .
                    </span>
                  </label>
                </div>

                <div className="rounded-xl border border-[#E2E8EB] bg-white p-4">
                  <p className="text-xs font-semibold uppercase tracking-wider text-[#526575]">
                    Optional communication preferences
                  </p>
                  <div className="mt-3 space-y-3">
                    <label className="flex items-start gap-3 text-sm text-[#12304A]">
                      <input
                        type="checkbox"
                        checked={emailConsent}
                        onChange={(e) => setEmailConsent(e.target.checked)}
                        className="mt-1 h-4 w-4 rounded border-[#D4DFE5] text-[#087F75] focus:ring-[#087F75]"
                      />
                      <span>
                        <span className="font-medium">Email appointment reminders</span>
                        <span className="block text-xs text-[#526575]">
                          Receive visit confirmations and reminders by email.
                        </span>
                      </span>
                    </label>
                    <label className="flex items-start gap-3 text-sm text-[#12304A]">
                      <input
                        type="checkbox"
                        checked={smsConsent}
                        onChange={(e) => setSmsConsent(e.target.checked)}
                        className="mt-1 h-4 w-4 rounded border-[#D4DFE5] text-[#087F75] focus:ring-[#087F75]"
                      />
                      <span>
                        <span className="font-medium">SMS appointment reminders</span>
                        <span className="block text-xs text-[#526575]">
                          Receive timely SMS reminders on your mobile number.
                        </span>
                      </span>
                    </label>
                  </div>
                </div>
              </div>
            )}

            {step === 4 && (
              <div className="divide-y divide-[#E2E8EB] rounded-xl border border-[#E2E8EB] bg-[#F5F8FA] text-sm">
                <div className="flex items-center justify-between gap-4 p-4">
                  <div>
                    <p className="text-xs font-semibold text-[#5F7180]">Personal information</p>
                    <p className="mt-0.5 font-medium text-[#12304A]">
                      {firstName} {lastName} &middot; {dateOfBirth} &middot; {phone}
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => setStep(0)}
                    className="text-xs font-semibold text-[#087F75] hover:underline"
                  >
                    Edit
                  </button>
                </div>
                <div className="flex items-center justify-between gap-4 p-4">
                  <div>
                    <p className="text-xs font-semibold text-[#5F7180]">Contact information</p>
                    <p className="mt-0.5 font-medium text-[#12304A]">
                      {[addressLine1, city, stateName, postalCode, country]
                        .filter(Boolean)
                        .join(", ") || "Not provided (optional)"}
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => setStep(1)}
                    className="text-xs font-semibold text-[#087F75] hover:underline"
                  >
                    Edit
                  </button>
                </div>
                <div className="flex items-center justify-between gap-4 p-4">
                  <div>
                    <p className="text-xs font-semibold text-[#5F7180]">Emergency contact</p>
                    <p className="mt-0.5 font-medium text-[#12304A]">
                      {emergencyName
                        ? `${emergencyName}${emergencyRelation ? ` (${emergencyRelation})` : ""}`
                        : "Not provided (optional)"}
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => setStep(2)}
                    className="text-xs font-semibold text-[#087F75] hover:underline"
                  >
                    Edit
                  </button>
                </div>
                <div className="flex items-center justify-between gap-4 p-4">
                  <div>
                    <p className="text-xs font-semibold text-[#5F7180]">Reminder preferences</p>
                    <p className="mt-0.5 font-medium text-[#12304A]">
                      Email: {emailConsent ? "Enabled" : "Off"} &middot; SMS:{" "}
                      {smsConsent ? "Enabled" : "Off"}
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => setStep(3)}
                    className="text-xs font-semibold text-[#087F75] hover:underline"
                  >
                    Edit
                  </button>
                </div>
              </div>
            )}

            <div className="mt-8 flex flex-wrap items-center justify-between gap-3 border-t border-[#E2E8EB] pt-5">
              <Button
                variant="secondary"
                disabled={step === 0 || onboardingMutation.isPending}
                onClick={() => {
                  setError(null);
                  setStep((prev) => Math.max(0, prev - 1));
                }}
              >
                <ArrowLeftIcon className="h-4 w-4" />
                Back
              </Button>
              <div className="flex items-center gap-2.5">
                {(step === 1 || step === 2) && (
                  <Button
                    variant="ghost"
                    disabled={onboardingMutation.isPending}
                    onClick={() => {
                      setError(null);
                      setStep((prev) => Math.min(prev + 1, STEPS.length - 1));
                    }}
                  >
                    Skip for now
                  </Button>
                )}
                <Button loading={onboardingMutation.isPending} onClick={handleNext}>
                  {step === 4 ? (
                    onboardingMutation.isPending ? (
                      "Saving..."
                    ) : (
                      "Complete setup"
                    )
                  ) : (
                    <>
                      Save &amp; continue
                      <ArrowRightIcon className="h-4 w-4" />
                    </>
                  )}
                </Button>
              </div>
            </div>
          </FadeUp>
        </div>
      </main>
    </div>
  );
}
