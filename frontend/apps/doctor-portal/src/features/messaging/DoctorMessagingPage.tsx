import { StatePanel, StatusBadge, useTenantContext } from "@mediconnect/ui";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { doctorApiClient } from "../../lib/api";

function formatDateTime(raw: string): string {
  const parsed = new Date(raw);
  if (Number.isNaN(parsed.getTime())) return raw;
  return parsed.toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function DoctorMessagingPage() {
  const queryClient = useQueryClient();
  const { selectedHospitalId } = useTenantContext();
  const [selectedThreadId, setSelectedThreadId] = useState<number | null>(null);
  const [showNewThread, setShowNewThread] = useState(false);
  const [patientId, setPatientId] = useState<number | "">("");
  const [subject, setSubject] = useState("");
  const [initialMessage, setInitialMessage] = useState("");
  const [replyText, setReplyText] = useState("");
  const [formError, setFormError] = useState<string | null>(null);

  const threadsQuery = useQuery({
    queryKey: ["doctor-messaging-threads", selectedHospitalId],
    queryFn: () => doctorApiClient.listDoctorMessageThreads(),
    enabled: selectedHospitalId !== null,
    retry: false,
  });

  const entitledPatientsQuery = useQuery({
    queryKey: ["doctor-messaging-patients", selectedHospitalId],
    queryFn: () => doctorApiClient.listDoctorPatients({ page: 1, page_size: 50 }),
    enabled: selectedHospitalId !== null && showNewThread,
    retry: false,
  });

  const activeThreadId = selectedThreadId ?? threadsQuery.data?.items[0]?.thread_id ?? null;

  const threadDetailQuery = useQuery({
    queryKey: ["doctor-messaging-thread", selectedHospitalId, activeThreadId],
    queryFn: () => doctorApiClient.getDoctorMessageThread(activeThreadId!),
    enabled: selectedHospitalId !== null && activeThreadId !== null,
    retry: false,
  });

  const createThreadMutation = useMutation({
    mutationFn: () =>
      doctorApiClient.createDoctorMessageThread({
        patient_id: Number(patientId),
        subject: subject.trim(),
        initial_message: initialMessage.trim(),
      }),
    onSuccess: async (created) => {
      setFormError(null);
      setShowNewThread(false);
      setSubject("");
      setInitialMessage("");
      setSelectedThreadId(created.thread_id);
      await queryClient.invalidateQueries({
        queryKey: ["doctor-messaging-threads", selectedHospitalId],
      });
    },
    onError: (err) => {
      setFormError(err instanceof Error ? err.message : "Unable to start secure conversation.");
    },
  });

  const sendReplyMutation = useMutation({
    mutationFn: () =>
      doctorApiClient.sendDoctorThreadMessage(activeThreadId!, {
        body: replyText.trim(),
      }),
    onSuccess: async () => {
      setFormError(null);
      setReplyText("");
      await Promise.all([
        queryClient.invalidateQueries({
          queryKey: ["doctor-messaging-thread", selectedHospitalId, activeThreadId],
        }),
        queryClient.invalidateQueries({
          queryKey: ["doctor-messaging-threads", selectedHospitalId],
        }),
      ]);
    },
    onError: (err) => {
      setFormError(err instanceof Error ? err.message : "Unable to send message.");
    },
  });

  if (selectedHospitalId === null) {
    return (
      <StatePanel
        variant="empty"
        title="No Active Hospital Selected"
        description="Select an authorized hospital in the header to access secure messaging."
      />
    );
  }

  const handleCreateSubmit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!patientId || subject.trim().length < 2 || !initialMessage.trim()) {
      setFormError("Select an entitled patient, enter a subject, and write an initial message.");
      return;
    }
    createThreadMutation.mutate();
  };

  const handleReplySubmit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!replyText.trim() || activeThreadId === null) return;
    sendReplyMutation.mutate();
  };

  return (
    <div className="space-y-6">
      <section className="rounded-xl border border-[#E5EAF0] bg-white p-5 shadow-xs flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-lg font-bold text-[#14243A]">Secure Clinical Messaging</h1>
          <p className="mt-0.5 text-xs text-[#66758A]">
            Hospital-scoped messaging restricted to patients with an active care relationship. All
            access is audited.
          </p>
        </div>
        <button
          type="button"
          onClick={() => {
            setShowNewThread((prev) => !prev);
            setFormError(null);
          }}
          className="rounded-lg bg-[#0B6F70] px-3.5 py-2 text-xs font-semibold text-white hover:bg-[#075557]"
        >
          {showNewThread ? "Close New Message" : "New Secure Thread"}
        </button>
      </section>

      {showNewThread && (
        <section className="rounded-xl border border-[#CBD5E1] bg-[#F8FAFC] p-5 shadow-xs">
          <form onSubmit={handleCreateSubmit} className="space-y-3 text-xs">
            <h2 className="text-sm font-semibold text-[#14243A]">Start Secure Conversation</h2>
            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label htmlFor="msg-patient" className="block font-semibold text-[#14243A]">
                  Entitled Patient *
                </label>
                <select
                  id="msg-patient"
                  value={patientId}
                  onChange={(e) => setPatientId(e.target.value ? Number(e.target.value) : "")}
                  className="mt-1 w-full rounded-lg border border-[#CBD5E1] bg-white px-3 py-2"
                >
                  <option value="">Select patient...</option>
                  {(entitledPatientsQuery.data?.items ?? []).map((p) => (
                    <option key={p.patient_id} value={p.patient_id}>
                      {p.full_name} ({p.medical_record_number ?? "No MRN"})
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label htmlFor="msg-subject" className="block font-semibold text-[#14243A]">
                  Subject *
                </label>
                <input
                  id="msg-subject"
                  type="text"
                  value={subject}
                  onChange={(e) => setSubject(e.target.value)}
                  placeholder="e.g., Lab result follow-up"
                  className="mt-1 w-full rounded-lg border border-[#CBD5E1] bg-white px-3 py-2"
                />
              </div>
            </div>
            <div>
              <label htmlFor="msg-initial-body" className="block font-semibold text-[#14243A]">
                Message *
              </label>
              <textarea
                id="msg-initial-body"
                rows={3}
                value={initialMessage}
                onChange={(e) => setInitialMessage(e.target.value)}
                placeholder="Write a secure clinical message..."
                className="mt-1 w-full rounded-lg border border-[#CBD5E1] bg-white px-3 py-2"
              />
            </div>
            {formError && <p role="alert" className="text-rose-700 font-medium">{formError}</p>}
            <div className="flex justify-end">
              <button
                type="submit"
                disabled={createThreadMutation.isPending}
                className="rounded-lg bg-[#1E40AF] px-4 py-2 font-semibold text-white hover:bg-[#1E3A8A] disabled:opacity-60"
              >
                {createThreadMutation.isPending ? "Sending..." : "Send Secure Message"}
              </button>
            </div>
          </form>
        </section>
      )}

      {threadsQuery.isPending ? (
        <div role="status" aria-label="Loading messages" className="h-64 animate-pulse rounded-xl bg-white p-6" />
      ) : threadsQuery.isError ? (
        <StatePanel
          variant="error"
          title="Unable to Load Messages"
          description="Could not retrieve your secure conversation threads."
          action={
            <button
              type="button"
              onClick={() => void threadsQuery.refetch()}
              className="rounded-lg bg-[#14243A] px-3.5 py-1.5 text-xs font-semibold text-white"
            >
              Retry
            </button>
          }
        />
      ) : threadsQuery.data?.items.length === 0 ? (
        <StatePanel
          variant="empty"
          title="No Conversation Threads Yet"
          description="Use New Secure Thread above to message an entitled patient."
        />
      ) : (
        <div className="grid gap-6 lg:grid-cols-12">
          <ul aria-label="Conversation threads" className="lg:col-span-4 space-y-2">
            {threadsQuery.data!.items.map((thread) => (
              <li key={thread.thread_id}>
                <button
                  type="button"
                  onClick={() => setSelectedThreadId(thread.thread_id)}
                  className={`w-full rounded-xl border p-3.5 text-left text-xs transition ${
                    activeThreadId === thread.thread_id
                      ? "border-[#0B6F70] bg-[#EAF7F5]/60"
                      : "border-[#E5EAF0] bg-white hover:bg-slate-50"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-[#14243A]">{thread.patient_name}</span>
                    {thread.unread_count > 0 && (
                      <StatusBadge tone="info">{thread.unread_count} unread</StatusBadge>
                    )}
                  </div>
                  <p className="mt-0.5 font-medium text-[#334155]">{thread.subject}</p>
                  <p className="mt-0.5 truncate text-[#66758A]">
                    {thread.last_message_preview ?? "No messages"}
                  </p>
                </button>
              </li>
            ))}
          </ul>

          <section className="lg:col-span-8 rounded-xl border border-[#E5EAF0] bg-white p-5 shadow-xs space-y-4">
            {threadDetailQuery.isPending ? (
              <p className="text-xs text-[#66758A]">Loading conversation history...</p>
            ) : threadDetailQuery.data ? (
              <>
                <div className="flex items-center justify-between border-b border-[#E5EAF0] pb-3">
                  <div>
                    <h2 className="text-sm font-bold text-[#14243A]">
                      {threadDetailQuery.data.subject}
                    </h2>
                    <p className="text-xs text-[#66758A]">
                      Patient: {threadDetailQuery.data.patient_name} (MRN:{" "}
                      {threadDetailQuery.data.medical_record_number ?? "Not assigned"})
                    </p>
                  </div>
                  <StatusBadge tone="success">{threadDetailQuery.data.thread_status}</StatusBadge>
                </div>

                <div className="space-y-2.5 max-h-80 overflow-y-auto">
                  {threadDetailQuery.data.messages.map((msg) => (
                    <div
                      key={msg.message_id}
                      className={`rounded-xl p-3 text-xs ${
                        msg.sender_role === "Doctor"
                          ? "ml-8 bg-[#EFF6FF] text-[#14243A]"
                          : "mr-8 bg-[#F8FAFC] border border-[#E5EAF0] text-[#14243A]"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2 text-[11px] text-[#66758A]">
                        <span className="font-semibold text-[#14243A]">{msg.sender_role}</span>
                        <span>{formatDateTime(msg.sent_at)}</span>
                      </div>
                      <p className="mt-1">{msg.body}</p>
                    </div>
                  ))}
                </div>

                {threadDetailQuery.data.thread_status === "Open" && (
                  <form onSubmit={handleReplySubmit} className="flex gap-2 border-t border-[#E5EAF0] pt-3">
                    <label htmlFor="msg-reply" className="sr-only">
                      Reply message
                    </label>
                    <input
                      id="msg-reply"
                      type="text"
                      value={replyText}
                      onChange={(e) => setReplyText(e.target.value)}
                      placeholder="Write a reply..."
                      className="flex-1 rounded-lg border border-[#CBD5E1] bg-white px-3 py-2 text-xs"
                    />
                    <button
                      type="submit"
                      disabled={!replyText.trim() || sendReplyMutation.isPending}
                      className="rounded-lg bg-[#0B6F70] px-4 py-2 text-xs font-semibold text-white hover:bg-[#075557] disabled:opacity-60"
                    >
                      {sendReplyMutation.isPending ? "Sending..." : "Send Reply"}
                    </button>
                  </form>
                )}
              </>
            ) : null}
          </section>
        </div>
      )}
    </div>
  );
}
