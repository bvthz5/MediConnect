import type { ErrorDetail } from "@mediconnect/shared-types";
import { StatePanel } from "@mediconnect/ui";

export interface ValidationFeedbackState {
  status: "passed" | "failed";
  message: string;
  errors: ErrorDetail[];
}

export interface ConfigurationValidationSummaryProps {
  feedback: ValidationFeedbackState | null;
}

export function ConfigurationValidationSummary({ feedback }: ConfigurationValidationSummaryProps) {
  if (!feedback) {
    return null;
  }

  if (feedback.status === "passed") {
    return (
      <StatePanel
        variant="success"
        title="Backend Validation Passed"
        description={feedback.message}
      />
    );
  }

  return (
    <div
      role="alert"
      aria-live="assertive"
      className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-rose-900"
    >
      <p className="text-sm font-semibold">Validation Failed</p>
      <p className="mt-1 text-xs text-rose-800">{feedback.message}</p>
      {feedback.errors.length > 0 && (
        <ul className="mt-2.5 list-disc space-y-1 pl-5 text-xs text-rose-800">
          {feedback.errors.map((err, idx) => (
            <li key={`${err.field ?? "field"}-${idx}`}>
              {err.field ? <span className="font-semibold">{err.field}: </span> : null}
              {err.message}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
