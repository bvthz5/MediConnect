import { zodResolver } from "@hookform/resolvers/zod";
import { ApiRequestError } from "@mediconnect/api-client";
import type {
  ErrorDetail,
  HospitalConfigurationResponse,
  HospitalConfigurationUpsertRequest,
} from "@mediconnect/shared-types";
import { StatePanel, StatusBadge, useTenantContext } from "@mediconnect/ui";
import {
  hospitalConfigurationFormSchema,
  type HospitalConfigurationFormValues,
} from "@mediconnect/validation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { useForm, type Path } from "react-hook-form";
import { useAdminAuth } from "../../auth/useAdminAuth";
import { adminApiClient } from "../../lib/api";
import {
  ConfigurationStatusCard,
} from "./components/ConfigurationStatusCard";
import {
  ConfigurationValidationSummary,
  type ValidationFeedbackState,
} from "./components/ConfigurationValidationSummary";
import { HospitalAddressSection } from "./components/HospitalAddressSection";
import { HospitalContactSection } from "./components/HospitalContactSection";
import { HospitalNameChangePanel } from "./components/HospitalNameChangePanel";
import { HospitalPreferencesPanel } from "./components/HospitalPreferencesPanel";
import { HospitalProfileSection } from "./components/HospitalProfileSection";

const EMPTY_FORM_VALUES: HospitalConfigurationFormValues = {
  profile: { name: "", registration_number: "" },
  contact: { email: "", phone: "" },
  address: {
    line1: "",
    line2: "",
    city: "",
    state: "",
    country: "",
    postal_code: "",
  },
};

function toFormValues(config: HospitalConfigurationResponse): HospitalConfigurationFormValues {
  return {
    profile: {
      name: config.hospital_identity?.hospital_name ?? config.profile?.name ?? "",
      registration_number:
        config.hospital_identity?.registration_number ?? config.profile?.registration_number ?? "",
    },
    contact: {
      email: config.contact?.email ?? "",
      phone: config.contact?.phone ?? "",
    },
    address: {
      line1: config.address?.line1 ?? "",
      line2: config.address?.line2 ?? "",
      city: config.address?.city ?? "",
      state: config.address?.state ?? "",
      country: config.address?.country ?? "",
      postal_code: config.address?.postal_code ?? "",
    },
  };
}

function toApiPayload(
  values: HospitalConfigurationFormValues,
): HospitalConfigurationUpsertRequest {
  const line2Trimmed = values.address.line2?.trim() ?? "";
  return {
    profile: {
      name: values.profile.name.trim(),
      registration_number: values.profile.registration_number.trim(),
    },
    contact: {
      email: values.contact.email.trim(),
      phone: values.contact.phone.trim(),
    },
    address: {
      line1: values.address.line1.trim(),
      line2: line2Trimmed.length > 0 ? line2Trimmed : null,
      city: values.address.city.trim(),
      state: values.address.state.trim(),
      country: values.address.country.trim(),
      postal_code: values.address.postal_code.trim(),
    },
  };
}

const VALID_FIELD_PATHS = new Set<string>([
  "profile.name",
  "profile.registration_number",
  "contact.email",
  "contact.phone",
  "address.line1",
  "address.line2",
  "address.city",
  "address.state",
  "address.country",
  "address.postal_code",
]);

function normalizeServerFieldPath(field: string | null): Path<HospitalConfigurationFormValues> | null {
  if (!field) {
    return null;
  }
  const stripped = field.startsWith("body.") ? field.slice(5) : field;
  if (VALID_FIELD_PATHS.has(stripped)) {
    return stripped as Path<HospitalConfigurationFormValues>;
  }
  return null;
}

function ConfigurationSkeleton() {
  return (
    <div aria-label="Loading hospital configuration" className="grid gap-6 lg:grid-cols-3">
      <div className="space-y-6 lg:col-span-2">
        {Array.from({ length: 3 }).map((_, idx) => (
          <div
            key={idx}
            className="animate-pulse rounded-2xl border border-[#E5EAF1] bg-white p-6"
          >
            <div className="h-4 w-40 rounded bg-slate-200" />
            <div className="mt-2 h-3 w-64 rounded bg-slate-100" />
            <div className="mt-5 grid gap-4 sm:grid-cols-2">
              <div className="h-10 rounded-xl bg-slate-100" />
              <div className="h-10 rounded-xl bg-slate-100" />
            </div>
          </div>
        ))}
      </div>
      <div className="animate-pulse rounded-2xl border border-[#E5EAF1] bg-white p-6">
        <div className="h-4 w-36 rounded bg-slate-200" />
        <div className="mt-4 h-20 rounded-xl bg-slate-100" />
        <div className="mt-5 h-10 rounded-xl bg-slate-200" />
      </div>
    </div>
  );
}

export function HospitalConfigurationPage() {
  const queryClient = useQueryClient();
  const { principal } = useAdminAuth();
  const { selectedHospitalId } = useTenantContext();
  const configQueryKey = [
    "hospital-configuration",
    selectedHospitalId,
    principal?.subject_id ?? "none",
  ] as const;
  const [saveNotice, setSaveNotice] = useState<string | null>(null);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [statusError, setStatusError] = useState<string | null>(null);
  const [validationFeedback, setValidationFeedback] = useState<ValidationFeedbackState | null>(
    null,
  );
  const [confirmAction, setConfirmAction] = useState<"activate" | "deactivate" | null>(null);
  const [nameChangeOpen, setNameChangeOpen] = useState(false);

  const configQuery = useQuery({
    queryKey: configQueryKey,
    queryFn: () => adminApiClient.getHospitalConfiguration(),
    enabled: selectedHospitalId !== null,
    retry: false,
  });

  const {
    register,
    handleSubmit,
    getValues,
    reset,
    setError,
    clearErrors,
    formState: { errors, isDirty },
  } = useForm<HospitalConfigurationFormValues>({
    resolver: zodResolver(hospitalConfigurationFormSchema),
    defaultValues: EMPTY_FORM_VALUES,
  });

  useEffect(() => {
    if (configQuery.data) {
      reset(toFormValues(configQuery.data));
    }
  }, [configQuery.data, reset]);

  const applyServerValidationErrors = (details: ErrorDetail[]) => {
    for (const detail of details) {
      const path = normalizeServerFieldPath(detail.field);
      if (path) {
        setError(path, { type: "server", message: detail.message });
      }
    }
  };

  const saveMutation = useMutation({
    mutationFn: (payload: HospitalConfigurationUpsertRequest) =>
      adminApiClient.upsertHospitalConfiguration(payload),
    onSuccess: (updated) => {
      queryClient.setQueryData(configQueryKey, updated);
      reset(toFormValues(updated));
      setSaveError(null);
      setStatusError(null);
      setValidationFeedback(null);
      setSaveNotice("Hospital configuration saved successfully.");
    },
    onError: (err) => {
      setSaveNotice(null);
      if (err instanceof ApiRequestError) {
        applyServerValidationErrors(err.details);
        setSaveError(err.message);
      } else {
        setSaveError("Unable to save hospital configuration. Please try again.");
      }
    },
  });

  const validateMutation = useMutation({
    mutationFn: (payload: HospitalConfigurationUpsertRequest) =>
      adminApiClient.validateHospitalConfiguration(payload),
    onSuccess: (result) => {
      if (result.valid) {
        setValidationFeedback({
          status: "passed",
          message: "All proposed hospital configuration fields passed server-side validation (not yet saved).",
          errors: [],
        });
      } else {
        applyServerValidationErrors(result.errors);
        setValidationFeedback({
          status: "failed",
          message: "Server validation found issues in the proposed configuration.",
          errors: result.errors,
        });
      }
    },
    onError: (err) => {
      if (err instanceof ApiRequestError) {
        applyServerValidationErrors(err.details);
        setValidationFeedback({
          status: "failed",
          message: err.message,
          errors: err.details,
        });
      } else {
        setValidationFeedback({
          status: "failed",
          message: "Unable to validate hospital configuration right now.",
          errors: [],
        });
      }
    },
  });

  const activateMutation = useMutation({
    mutationFn: () => adminApiClient.activateHospitalConfiguration(),
    onSuccess: (updated) => {
      queryClient.setQueryData(configQueryKey, updated);
      setStatusError(null);
      setSaveError(null);
      setConfirmAction(null);
      setSaveNotice("Hospital configuration activated.");
    },
    onError: (err) => {
      setConfirmAction(null);
      setSaveNotice(null);
      setStatusError(
        err instanceof Error ? err.message : "Unable to activate hospital configuration.",
      );
    },
  });

  const deactivateMutation = useMutation({
    mutationFn: () => adminApiClient.deactivateHospitalConfiguration(),
    onSuccess: (updated) => {
      queryClient.setQueryData(configQueryKey, updated);
      setStatusError(null);
      setSaveError(null);
      setConfirmAction(null);
      setSaveNotice("Hospital configuration deactivated.");
    },
    onError: (err) => {
      setConfirmAction(null);
      setSaveNotice(null);
      setStatusError(
        err instanceof Error ? err.message : "Unable to deactivate hospital configuration.",
      );
    },
  });

  const draftMutation = useMutation({
    mutationFn: (values: HospitalConfigurationFormValues) =>
      adminApiClient.saveHospitalConfigurationDraft({
        contact: {
          email: values.contact.email.trim() || null,
          phone: values.contact.phone.trim() || null,
        },
        address: {
          line1: values.address.line1.trim() || null,
          line2: values.address.line2?.trim() || null,
          city: values.address.city.trim() || null,
          state: values.address.state.trim() || null,
          country: values.address.country.trim() || null,
          postal_code: values.address.postal_code.trim() || null,
        },
      }),
    onSuccess: (updated) => {
      queryClient.setQueryData(configQueryKey, updated);
      reset(toFormValues(updated));
      setSaveError(null);
      setStatusError(null);
      setValidationFeedback(null);
      setSaveNotice("Hospital configuration draft saved.");
    },
    onError: (err) => {
      setSaveNotice(null);
      if (err instanceof ApiRequestError) {
        applyServerValidationErrors(err.details);
        setSaveError(err.message);
      } else {
        setSaveError("Unable to save configuration draft. Please try again.");
      }
    },
  });

  const isMutating =
    saveMutation.isPending ||
    draftMutation.isPending ||
    validateMutation.isPending ||
    activateMutation.isPending ||
    deactivateMutation.isPending;

  const onSubmitSave = handleSubmit((values) => {
    setSaveNotice(null);
    setSaveError(null);
    setValidationFeedback(null);
    saveMutation.mutate(toApiPayload(values));
  });

  const handleValidateClick = () => {
    setSaveNotice(null);
    setSaveError(null);
    clearErrors();
    validateMutation.mutate(toApiPayload(getValues()));
  };

  if (configQuery.isPending) {
    return (
      <div className="space-y-6">
        <div className="rounded-2xl bg-[#0B1428] px-6 py-6 text-white sm:px-8">
          <h2 className="text-2xl font-semibold tracking-tight">Hospital Configuration</h2>
          <p className="mt-1 text-sm text-slate-300">
            Manage hospital identity, official contact information, registered address and
            configuration status.
          </p>
        </div>
        <ConfigurationSkeleton />
      </div>
    );
  }

  if (configQuery.isError) {
    const isForbidden =
      configQuery.error instanceof ApiRequestError && configQuery.error.statusCode === 403;
    return (
      <div className="space-y-6">
        <div className="rounded-2xl bg-[#0B1428] px-6 py-6 text-white sm:px-8">
          <h2 className="text-2xl font-semibold tracking-tight">Hospital Configuration</h2>
          <p className="mt-1 text-sm text-slate-300">
            Manage hospital identity, official contact information, registered address and
            configuration status.
          </p>
        </div>
        <div className="rounded-2xl border border-[#E5EAF1] bg-white p-6">
          <StatePanel
            variant="error"
            title={
              isForbidden
                ? "Administrator Authorization Required"
                : "Unable to Load Hospital Configuration"
            }
            description={configQuery.error.message}
            action={
              <button
                type="button"
                onClick={() => void configQuery.refetch()}
                className="rounded-lg bg-[#0B1428] px-4 py-2 text-xs font-semibold text-white hover:bg-[#14233D]"
              >
                Retry Load
              </button>
            }
          />
        </div>
      </div>
    );
  }

  const config = configQuery.data;

  return (
    <div className="space-y-6">
      {/* Page Hero Header */}
      <section
        aria-labelledby="hc-page-heading"
        className="rounded-2xl bg-[#0B1428] px-6 py-6 text-white sm:px-8"
      >
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-teal-300">
              MediConnect · Administration
            </p>
            <h2 id="hc-page-heading" className="mt-1.5 text-2xl font-semibold tracking-tight">
              Hospital Configuration
            </h2>
            <p className="mt-1 max-w-2xl text-sm text-slate-300">
              Manage hospital identity, official contact information, registered address and
              configuration status.
            </p>
          </div>
          <StatusBadge tone={config.is_active ? "success" : "neutral"}>
            {config.is_configured ? (config.is_active ? "Active" : "Inactive") : "Unconfigured"}
          </StatusBadge>
        </div>
      </section>

      {!config.is_configured && (
        <StatePanel
          variant="empty"
          title="No Hospital Configuration Saved Yet"
          description="Complete the hospital profile, contact information, and registered address below to create the initial configuration."
        />
      )}

      {saveNotice && (
        <StatePanel variant="success" title="Configuration Updated" description={saveNotice} />
      )}

      {saveError && (
        <StatePanel variant="error" title="Unable to Save Configuration" description={saveError} />
      )}

      <ConfigurationValidationSummary feedback={validationFeedback} />

      <div className="grid gap-6 lg:grid-cols-3">
        <form onSubmit={onSubmitSave} noValidate className="space-y-6 lg:col-span-2">
          <HospitalProfileSection
            register={register}
            errors={errors}
            disabled={isMutating}
            hospitalIdentity={config.hospital_identity}
            onRequestNameChange={() => setNameChangeOpen(true)}
          />
          <HospitalContactSection register={register} errors={errors} disabled={isMutating} />
          <HospitalAddressSection register={register} errors={errors} disabled={isMutating} />

          <div className="flex flex-wrap items-center justify-end gap-3 rounded-2xl border border-[#E5EAF1] bg-white px-5 py-4">
            {typeof adminApiClient.saveHospitalConfigurationDraft === "function" && (
              <button
                type="button"
                disabled={isMutating}
                onClick={() => {
                  setSaveNotice(null);
                  setSaveError(null);
                  clearErrors();
                  draftMutation.mutate(getValues());
                }}
                className="cursor-pointer rounded-xl border border-[#E5EAF1] bg-white px-4 py-2.5 text-xs font-semibold text-[#14213D] transition hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-500 disabled:cursor-not-allowed disabled:opacity-50"
              >
                {draftMutation.isPending ? "Saving Draft..." : "Save Draft"}
              </button>
            )}
            <button
              type="button"
              disabled={isMutating}
              onClick={handleValidateClick}
              className="cursor-pointer rounded-xl border border-[#E5EAF1] bg-white px-4 py-2.5 text-xs font-semibold text-[#14213D] transition hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-500 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {validateMutation.isPending ? "Validating..." : "Validate Configuration"}
            </button>

            <button
              type="submit"
              disabled={isMutating}
              className="cursor-pointer rounded-xl bg-[#0B1428] px-5 py-2.5 text-xs font-semibold text-white transition hover:bg-[#14233D] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-500 focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {saveMutation.isPending ? "Saving Configuration..." : "Save Configuration"}
            </button>
          </div>
        </form>

        <div>
          <ConfigurationStatusCard
            config={config}
            hasUnsavedChanges={isDirty}
            isBusy={isMutating}
            statusError={statusError}
            onRequestActivate={() => {
              setStatusError(null);
              setConfirmAction("activate");
            }}
            onRequestDeactivate={() => {
              setStatusError(null);
              setConfirmAction("deactivate");
            }}
          />
        </div>
      </div>

      {/* Accessible Confirmation Dialog (Activate / Deactivate) */}
      {confirmAction && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="confirm-dialog-title"
          className="fixed inset-0 z-50 flex items-center justify-center bg-[#0B1428]/60 p-4"
          onKeyDown={(event) => {
            if (event.key === "Escape" && !isMutating) {
              setConfirmAction(null);
            }
          }}
        >
          <div className="w-full max-w-md rounded-2xl border border-[#E5EAF1] bg-white p-6 shadow-2xl">
            <h3 id="confirm-dialog-title" className="text-base font-semibold text-[#14213D]">
              {confirmAction === "activate"
                ? "Confirm Configuration Activation"
                : "Confirm Configuration Deactivation"}
            </h3>
            <p className="mt-2 text-sm text-[#64748B]">
              {confirmAction === "activate"
                ? "Activating marks the hospital configuration as active after backend validation."
                : "Deactivating marks the configuration inactive without deleting any saved hospital details."}
            </p>
            <div className="mt-6 flex justify-end gap-3">
              <button
                type="button"
                disabled={isMutating}
                onClick={() => setConfirmAction(null)}
                className="cursor-pointer rounded-xl border border-[#E5EAF1] bg-white px-4 py-2 text-xs font-semibold text-[#14213D] hover:bg-slate-50"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={isMutating}
                onClick={() => {
                  if (confirmAction === "activate") {
                    activateMutation.mutate();
                  } else {
                    deactivateMutation.mutate();
                  }
                }}
                className={`cursor-pointer rounded-xl px-4 py-2 text-xs font-semibold text-white ${
                  confirmAction === "activate"
                    ? "bg-teal-600 hover:bg-teal-700"
                    : "bg-rose-600 hover:bg-rose-700"
                }`}
              >
                {confirmAction === "activate" ? "Confirm Activate" : "Confirm Deactivate"}
              </button>
            </div>
          </div>
        </div>
      )}

      <HospitalNameChangePanel
        currentHospitalName={
          config.hospital_identity?.hospital_name ?? config.profile?.name ?? "Hospital"
        }
        openRequestForm={nameChangeOpen}
        onToggleRequestForm={setNameChangeOpen}
      />

      <HospitalPreferencesPanel />
    </div>
  );
}
