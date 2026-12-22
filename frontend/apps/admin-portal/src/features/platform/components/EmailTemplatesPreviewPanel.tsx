import type {
  PlatformEmailTemplateKey,
  PlatformEmailTestSendResponse,
} from "@mediconnect/shared-types";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { AdminIcon } from "../../../components/AdminIcon";
import {
  extractPlatformError,
  fetchPlatformEmailProviderStatus,
  platformKeys,
  previewPlatformEmailTemplate,
  sendPlatformTestEmail,
} from "../platformApi";
import { ErrorState, SemanticBadge, TableSkeleton } from "./PlatformPrimitives";
import { useToast } from "./ToastProvider";

const DEFAULT_TEMPLATE_OPTIONS: ReadonlyArray<{
  template_key: PlatformEmailTemplateKey;
  label: string;
}> = [
  { template_key: "hospital_admin_invitation", label: "Hospital Administrator Invitation" },
  { template_key: "doctor_invitation", label: "Doctor Invitation" },
  { template_key: "invitation_reminder", label: "Invitation Reminder" },
  { template_key: "welcome", label: "Welcome" },
  { template_key: "account_activated", label: "Account Activated" },
  { template_key: "account_suspended", label: "Account Suspended" },
  { template_key: "invitation_revoked", label: "Invitation Revoked" },
];

export function EmailTemplatesPreviewPanel() {
  const { pushToast } = useToast();
  const [selectedTemplate, setSelectedTemplate] = useState<PlatformEmailTemplateKey>(
    "hospital_admin_invitation",
  );
  const [viewMode, setViewMode] = useState<"html" | "plain">("html");
  const [testRecipient, setTestRecipient] = useState("");
  const [confirmTestSend, setConfirmTestSend] = useState(false);
  const [lastTestResult, setLastTestResult] = useState<PlatformEmailTestSendResponse | null>(null);

  const statusQuery = useQuery({
    queryKey: platformKeys.emailProviderStatus,
    queryFn: () => fetchPlatformEmailProviderStatus(),
  });

  const previewQuery = useQuery({
    queryKey: ["platform", "email-template-preview", selectedTemplate],
    queryFn: () => previewPlatformEmailTemplate({ template_key: selectedTemplate }),
  });

  const testSendMutation = useMutation({
    mutationFn: () =>
      sendPlatformTestEmail({
        template_key: selectedTemplate,
        recipient_email: testRecipient.trim(),
        confirm_send: confirmTestSend,
      }),
    onSuccess: (res) => {
      setLastTestResult(res);
      setConfirmTestSend(false);
      const sent = res.submission_status === "sent" || res.submission_status === "accepted";
      pushToast({
        tone: sent ? "success" : res.submission_status === "not_configured" ? "warning" : "error",
        title: sent
          ? "Test email submitted"
          : res.submission_status === "not_configured"
            ? "Email provider not configured"
            : "Test email submission failed",
        description: res.detail,
      });
    },
    onError: (err) => {
      pushToast({
        tone: "error",
        title: "Test email failed",
        description: extractPlatformError(err, "Unable to send test email."),
      });
    },
  });

  const status = statusQuery.data;
  const templates = status?.available_templates?.length
    ? status.available_templates
    : DEFAULT_TEMPLATE_OPTIONS;

  return (
    <div className="mc-tab-enter space-y-5">
      {/* Provider Status Card */}
      <section className="rounded-lg border border-slate-200 bg-white p-5 shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="text-sm font-semibold text-slate-900">
              Branded Email Provider Configuration
            </h3>
            <p className="mt-0.5 text-xs text-slate-500">
              Provider-independent transactional email delivery for MediConnect HTML templates.
              Credentials and API keys are never exposed in this UI.
            </p>
          </div>
          <div className="flex items-center gap-2">
            {status && (
              <SemanticBadge tone={status.configured ? "success" : "warning"}>
                {status.configured ? "Provider Configured" : "Provider Not Configured"}
              </SemanticBadge>
            )}
            <button
              type="button"
              onClick={() => void statusQuery.refetch()}
              className="inline-flex items-center gap-1.5 rounded-md border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              <AdminIcon name="refresh" className="h-3.5 w-3.5" />
              Verify Status
            </button>
          </div>
        </div>

        {statusQuery.isLoading ? (
          <div className="mt-4">
            <TableSkeleton rows={2} cols={4} />
          </div>
        ) : statusQuery.isError ? (
          <div className="mt-4">
            <ErrorState
              title="Unable to load email provider status"
              description={extractPlatformError(
                statusQuery.error,
                "Failed to fetch email provider configuration.",
              )}
              onRetry={() => void statusQuery.refetch()}
            />
          </div>
        ) : status ? (
          <dl className="mt-4 grid grid-cols-1 gap-3 rounded-lg border border-slate-200/80 bg-slate-50/70 p-4 text-xs sm:grid-cols-4">
            <div>
              <dt className="text-slate-500">Configured Provider</dt>
              <dd className="mt-1 font-mono font-semibold uppercase text-slate-900">
                {status.provider}
              </dd>
            </div>
            <div>
              <dt className="text-slate-500">Sender Address</dt>
              <dd className="mt-1 font-medium text-slate-900">
                {status.sender_address
                  ? `${status.sender_name} <${status.sender_address}>`
                  : "Not configured"}
              </dd>
            </div>
            <div>
              <dt className="text-slate-500">Connection Status</dt>
              <dd className="mt-1 font-semibold text-slate-900">{status.connection_status}</dd>
            </div>
            <div>
              <dt className="text-slate-500">Branded HTML Invitations</dt>
              <dd className="mt-1 font-semibold text-slate-900">
                {status.branded_html_enabled ? "Enabled" : "Disabled"}
              </dd>
            </div>
            <div className="sm:col-span-4">
              <dt className="text-slate-500">Diagnostic Detail</dt>
              <dd className="mt-0.5 text-slate-700">{status.detail}</dd>
            </div>
          </dl>
        ) : null}
      </section>

      {/* Template Preview + Test Send Grid */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
        {/* Preview Pane */}
        <section className="rounded-lg border border-slate-200 bg-white p-5 shadow-[0_1px_2px_rgba(15,23,42,0.04)] lg:col-span-2">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h3 className="text-sm font-semibold text-slate-900">Email Template Preview</h3>
              <p className="mt-0.5 text-xs text-slate-500">
                Renders sample values only. Previewing never creates Entra invitations or sends
                emails.
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <select
                aria-label="Select email template"
                value={selectedTemplate}
                onChange={(e) => setSelectedTemplate(e.target.value as PlatformEmailTemplateKey)}
                className="rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-800"
              >
                {templates.map((tpl) => (
                  <option key={tpl.template_key} value={tpl.template_key}>
                    {tpl.label}
                  </option>
                ))}
              </select>
              <div
                role="group"
                aria-label="Preview format"
                className="inline-flex rounded-md border border-slate-200 bg-slate-50 p-0.5 text-xs"
              >
                <button
                  type="button"
                  onClick={() => setViewMode("html")}
                  className={`rounded px-2.5 py-1 font-medium ${
                    viewMode === "html"
                      ? "bg-white text-indigo-700 shadow-xs"
                      : "text-slate-600 hover:text-slate-900"
                  }`}
                >
                  HTML
                </button>
                <button
                  type="button"
                  onClick={() => setViewMode("plain")}
                  className={`rounded px-2.5 py-1 font-medium ${
                    viewMode === "plain"
                      ? "bg-white text-indigo-700 shadow-xs"
                      : "text-slate-600 hover:text-slate-900"
                  }`}
                >
                  Plain Text
                </button>
              </div>
            </div>
          </div>

          {previewQuery.isLoading ? (
            <div className="mt-4">
              <TableSkeleton rows={5} cols={1} />
            </div>
          ) : previewQuery.isError ? (
            <div className="mt-4">
              <ErrorState
                title="Unable to render email preview"
                description={extractPlatformError(
                  previewQuery.error,
                  "Template rendering failed.",
                )}
                onRetry={() => void previewQuery.refetch()}
              />
            </div>
          ) : previewQuery.data ? (
            <div className="mt-4 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-slate-200 bg-slate-50 px-3 py-2 text-xs">
                <div>
                  <span className="font-medium text-slate-500">Subject: </span>
                  <span className="font-semibold text-slate-900">{previewQuery.data.subject}</span>
                </div>
                <SemanticBadge tone="info" showDot={false}>
                  Sample Preview · {previewQuery.data.rendering_status}
                </SemanticBadge>
              </div>

              {viewMode === "html" ? (
                <div className="overflow-hidden rounded-lg border border-slate-200 bg-slate-100">
                  <iframe
                    title="MediConnect email HTML preview"
                    sandbox=""
                    srcDoc={previewQuery.data.html_body}
                    className="h-[520px] w-full bg-white"
                  />
                </div>
              ) : (
                <pre className="max-h-[520px] overflow-auto whitespace-pre-wrap rounded-lg border border-slate-200 bg-slate-950 p-4 font-mono text-xs leading-relaxed text-slate-100">
                  {previewQuery.data.plain_body}
                </pre>
              )}
            </div>
          ) : null}
        </section>

        {/* Explicit Test Email Panel */}
        <section className="rounded-lg border border-slate-200 bg-white p-5 shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
          <h3 className="text-sm font-semibold text-slate-900">Send Test Email</h3>
          <p className="mt-1 text-xs leading-relaxed text-slate-500">
            Sends a sample rendering of the selected template to an explicitly entered recipient
            address. No real Entra invitation or user account is created.
          </p>

          <form
            className="mt-4 space-y-3"
            onSubmit={(e) => {
              e.preventDefault();
              if (!testRecipient.trim() || !confirmTestSend) return;
              testSendMutation.mutate();
            }}
          >
            <div>
              <label
                htmlFor="test-email-recipient"
                className="block text-xs font-medium text-slate-700"
              >
                Recipient Email Address
              </label>
              <input
                id="test-email-recipient"
                type="email"
                required
                placeholder="admin@hospital.org"
                value={testRecipient}
                onChange={(e) => setTestRecipient(e.target.value)}
                className="mt-1 w-full rounded-md border border-slate-300 px-3 py-1.5 text-xs text-slate-900 focus:border-indigo-500 focus:outline-none"
              />
            </div>

            <label className="flex items-start gap-2 rounded-md border border-slate-200 bg-slate-50 p-2.5 text-xs text-slate-700">
              <input
                type="checkbox"
                checked={confirmTestSend}
                onChange={(e) => setConfirmTestSend(e.target.checked)}
                className="mt-0.5 h-3.5 w-3.5 rounded border-slate-300 text-indigo-700"
              />
              <span>
                I confirm sending a sample <strong>{selectedTemplate}</strong> test email to this
                recipient address.
              </span>
            </label>

            <button
              type="submit"
              disabled={
                !testRecipient.trim() || !confirmTestSend || testSendMutation.isPending
              }
              className="w-full rounded-md bg-indigo-700 px-3 py-2 text-xs font-semibold text-white hover:bg-indigo-800 disabled:cursor-not-allowed disabled:opacity-45"
            >
              {testSendMutation.isPending ? "Submitting Test Email..." : "Send Sample Test Email"}
            </button>
          </form>

          {lastTestResult && (
            <div className="mt-4 rounded-lg border border-slate-200 bg-slate-50 p-3.5 text-xs">
              <p className="font-semibold text-slate-900">Last Test Email Result</p>
              <dl className="mt-2 space-y-1.5">
                <div className="flex justify-between gap-2">
                  <dt className="text-slate-500">Provider Status</dt>
                  <dd className="font-medium text-slate-900">
                    {lastTestResult.provider_configured ? "Configured" : "Not Configured"} (
                    {lastTestResult.provider})
                  </dd>
                </div>
                <div className="flex justify-between gap-2">
                  <dt className="text-slate-500">Sender Address</dt>
                  <dd className="font-medium text-slate-900">
                    {lastTestResult.sender_address ?? "Not configured"}
                  </dd>
                </div>
                <div className="flex justify-between gap-2">
                  <dt className="text-slate-500">Connection Status</dt>
                  <dd className="font-medium text-slate-900">{lastTestResult.connection_status}</dd>
                </div>
                <div className="flex justify-between gap-2">
                  <dt className="text-slate-500">Template Rendering</dt>
                  <dd className="font-medium text-slate-900">{lastTestResult.rendering_status}</dd>
                </div>
                <div className="flex justify-between gap-2">
                  <dt className="text-slate-500">Submission Status</dt>
                  <dd className="font-semibold text-slate-900">
                    {lastTestResult.submission_status}
                  </dd>
                </div>
                {lastTestResult.provider_message_id && (
                  <div className="flex justify-between gap-2">
                    <dt className="text-slate-500">Provider Message ID</dt>
                    <dd className="break-all font-mono text-[11px] text-slate-800">
                      {lastTestResult.provider_message_id}
                    </dd>
                  </div>
                )}
              </dl>
              <p className="mt-2 border-t border-slate-200 pt-2 text-[11px] text-slate-700">
                {lastTestResult.detail}
              </p>
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
