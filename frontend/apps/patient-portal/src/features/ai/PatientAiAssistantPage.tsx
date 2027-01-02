import type { PatientAiChatResponse } from "@mediconnect/shared-types";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { AnimatedPage, SkeletonLoader } from "../../components/Motion";
import { SparklesIcon } from "../../components/ui/Icons";
import { Alert, Button, PageHeader } from "../../components/ui/Primitives";
import { patientApiClient } from "../../lib/api";

interface UiChatEntry {
  id: string;
  role: "user" | "assistant";
  content: string;
  response?: PatientAiChatResponse;
}

const STARTER_PROMPTS = [
  "Summarize my active prescriptions",
  "What did my last consultation note say?",
  "Help me prepare for my next appointment",
  "I have a fever and sore throat — who should I see?",
] as const;

export function PatientAiAssistantPage() {
  const [input, setInput] = useState("");
  const [messages, setMessages] = useState<UiChatEntry[]>([]);
  const [error, setError] = useState<string | null>(null);

  const briefQuery = useQuery({
    queryKey: ["patient-ai-health-brief"],
    queryFn: () => patientApiClient.getPatientAiHealthBrief(),
    retry: false,
  });

  const chatMutation = useMutation({
    mutationFn: (text: string) =>
      patientApiClient.chatWithPatientAi({
        message: text,
        history: messages.slice(-8).map((m) => ({ role: m.role, content: m.content })),
      }),
    onSuccess: (res) => {
      setError(null);
      setMessages((prev) => [
        ...prev,
        {
          id: `assistant-${Date.now()}`,
          role: "assistant",
          content: res.reply,
          response: res,
        },
      ]);
    },
    onError: (err) => {
      setError(err instanceof Error ? err.message : "Unable to reach AI Care Assistant.");
    },
  });

  const sendMessage = (text: string) => {
    const trimmed = text.trim();
    if (!trimmed || chatMutation.isPending) return;
    setError(null);
    setMessages((prev) => [
      ...prev,
      { id: `user-${Date.now()}`, role: "user", content: trimmed },
    ]);
    setInput("");
    chatMutation.mutate(trimmed);
  };

  const handleSubmit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    sendMessage(input);
  };

  return (
    <AnimatedPage className="space-y-6">
      <PageHeader
        eyebrow="Intelligent Care Navigation"
        title="AI Care Assistant"
        description="Ask questions about your appointments, prescriptions, medical history, or symptoms — grounded live in your MediConnect records and hospital directory."
      />

      {/* Dynamic Personalized Daily Brief */}
      {briefQuery.isPending ? (
        <SkeletonLoader className="h-32 w-full" />
      ) : briefQuery.data ? (
        <section className="rounded-2xl border border-[#087F75]/25 bg-[#EAF7F5]/60 p-5 sm:p-6">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <SparklesIcon className="h-5 w-5 text-[#087F75]" />
              <h2 className="text-base font-bold text-[#12304A]">{briefQuery.data.greeting}</h2>
            </div>
            <span className="rounded-full bg-white px-2.5 py-0.5 text-[11px] font-semibold text-[#087F75]">
              Live Profile Grounded
            </span>
          </div>
          <p className="mt-1.5 text-sm text-[#526575]">{briefQuery.data.summary}</p>
          {briefQuery.data.highlights.length > 0 && (
            <ul className="mt-3 space-y-1 text-xs text-[#12304A]">
              {briefQuery.data.highlights.map((h) => (
                <li key={h}>&bull; {h}</li>
              ))}
            </ul>
          )}
        </section>
      ) : null}

      {/* Chat Workspace */}
      <section className="rounded-2xl border border-[#E2E8EB] bg-white p-5 shadow-2xs sm:p-6">
        <div className="flex flex-wrap gap-2 border-b border-[#E2E8EB] pb-4">
          {STARTER_PROMPTS.map((prompt) => (
            <button
              key={prompt}
              type="button"
              disabled={chatMutation.isPending}
              onClick={() => sendMessage(prompt)}
              className="rounded-full border border-[#D4DFE5] bg-[#F5F8FA] px-3.5 py-1.5 text-xs font-medium text-[#12304A] transition hover:border-[#087F75] hover:bg-[#EAF7F5]"
            >
              {prompt}
            </button>
          ))}
        </div>

        <div className="mt-4 max-h-[420px] min-h-[220px] space-y-4 overflow-y-auto pr-1">
          {messages.length === 0 ? (
            <div className="rounded-xl border border-dashed border-[#D4DFE5] bg-[#F5F8FA]/60 p-6 text-center">
              <p className="text-sm font-semibold text-[#12304A]">
                How can I help with your care today?
              </p>
              <p className="mt-1 text-xs text-[#526575]">
                Tap a suggestion above or type any question about your symptoms, doctors,
                prescriptions, or upcoming video consultations.
              </p>
            </div>
          ) : (
            messages.map((m) => (
              <div
                key={m.id}
                className={`flex flex-col ${m.role === "user" ? "items-end" : "items-start"}`}
              >
                <div
                  className={`max-w-[85%] rounded-2xl px-4 py-3 text-sm leading-relaxed ${
                    m.role === "user"
                      ? "bg-[#087F75] text-white"
                      : "border border-[#E2E8EB] bg-[#F5F8FA] text-[#12304A]"
                  }`}
                >
                  <p className="whitespace-pre-line">{m.content}</p>
                </div>

                {m.response?.urgency_level === "urgent_emergency" && (
                  <Alert tone="error" className="mt-2 max-w-[85%]">
                    Urgent symptom notice: please contact emergency medical services immediately.
                  </Alert>
                )}

                {m.response && m.response.suggested_doctors.length > 0 && (
                  <div className="mt-2.5 grid w-full max-w-[85%] gap-2 sm:grid-cols-2">
                    {m.response.suggested_doctors.map((doc) => (
                      <div
                        key={`${doc.doctor_id}-${doc.hospital_id}`}
                        className="rounded-xl border border-[#E2E8EB] bg-white p-3 shadow-2xs"
                      >
                        <p className="text-sm font-bold text-[#12304A]">{doc.doctor_name}</p>
                        <p className="text-xs text-[#526575]">{doc.hospital_name}</p>
                        {doc.specialties.length > 0 && (
                          <p className="mt-1 text-[11px] font-medium text-[#087F75]">
                            {doc.specialties.slice(0, 3).join(" · ")}
                          </p>
                        )}
                        <div className="mt-2.5 flex flex-wrap gap-2">
                          <Link
                            to={`/appointments?doctor_id=${doc.doctor_id}&hospital_id=${doc.hospital_id}`}
                            className="inline-flex rounded-lg bg-[#087F75] px-3 py-1 text-xs font-semibold text-white hover:bg-[#066B63]"
                          >
                            Book Slot
                          </Link>
                          <Link
                            to={`/doctors/${doc.doctor_id}`}
                            className="inline-flex rounded-lg border border-[#D4DFE5] px-3 py-1 text-xs font-semibold text-[#12304A] hover:bg-[#F5F8FA]"
                          >
                            View Profile
                          </Link>
                        </div>
                      </div>
                    ))}
                  </div>
                )}

                {m.response && m.response.suggested_actions.length > 0 && (
                  <div className="mt-2 flex flex-wrap gap-2">
                    {m.response.suggested_actions.map((act) => (
                      <Link
                        key={act.route + act.label}
                        to={act.route}
                        className="rounded-lg border border-[#087F75]/30 bg-[#EAF7F5] px-3 py-1 text-xs font-semibold text-[#087F75] hover:bg-[#d7f0ec]"
                      >
                        {act.label} &rarr;
                      </Link>
                    ))}
                  </div>
                )}

                {m.response && m.response.follow_up_prompts.length > 0 && (
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {m.response.follow_up_prompts.map((fp) => (
                      <button
                        key={fp}
                        type="button"
                        onClick={() => sendMessage(fp)}
                        className="rounded-full border border-[#E2E8EB] bg-white px-2.5 py-1 text-[11px] text-[#526575] hover:border-[#087F75] hover:text-[#087F75]"
                      >
                        {fp}
                      </button>
                    ))}
                  </div>
                )}
              </div>
            ))
          )}
        </div>

        {error && (
          <Alert tone="error" className="mt-3">
            {error}
          </Alert>
        )}

        <form onSubmit={handleSubmit} className="mt-4 flex gap-2 border-t border-[#E2E8EB] pt-4">
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Describe your symptoms or ask about your records, prescriptions, or visits..."
            aria-label="Ask AI Care Assistant"
            className="min-h-[44px] flex-1 rounded-xl border border-[#D4DFE5] bg-white px-3.5 py-2 text-sm text-[#12304A] focus:border-[#087F75] focus:outline-none focus:ring-2 focus:ring-[#087F75]/20"
          />
          <Button type="submit" loading={chatMutation.isPending} disabled={!input.trim()}>
            Ask AI
          </Button>
        </form>
      </section>
    </AnimatedPage>
  );
}
