import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { DoctorMessagingPage } from "./DoctorMessagingPage";

const apiMocks = vi.hoisted(() => ({
  listDoctorMessageThreads: vi.fn(),
  listDoctorPatients: vi.fn(),
  createDoctorMessageThread: vi.fn(),
  getDoctorMessageThread: vi.fn(),
  sendDoctorThreadMessage: vi.fn(),
}));

vi.mock("@mediconnect/ui", async () => {
  const actual = await vi.importActual<typeof import("@mediconnect/ui")>("@mediconnect/ui");
  return {
    ...actual,
    useTenantContext: () => ({
      selectedHospitalId: 7,
      selectedHospital: null,
      hospitals: [],
      setSelectedHospitalId: vi.fn(),
    }),
  };
});

vi.mock("../../lib/api", () => ({
  doctorApiClient: apiMocks,
}));

function renderMessaging() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <DoctorMessagingPage />
    </QueryClientProvider>,
  );
}

describe("DoctorMessagingPage", () => {
  beforeEach(() => {
    apiMocks.listDoctorMessageThreads.mockResolvedValue({
      items: [
        {
          thread_id: 1,
          hospital_id: 7,
          doctor_id: 101,
          patient_id: 201,
          patient_name: "Maya Alpha",
          medical_record_number: "MRN-A-100",
          consultation_id: null,
          subject: "Lab Follow-Up",
          thread_status: "Open",
          unread_count: 1,
          last_message_preview: "Thank you, Doctor!",
          created_at: "2026-12-29T09:00:00Z",
          last_message_at: "2026-12-29T10:00:00Z",
        },
      ],
      total: 1,
    });
    apiMocks.getDoctorMessageThread.mockResolvedValue({
      thread_id: 1,
      hospital_id: 7,
      doctor_id: 101,
      patient_id: 201,
      patient_name: "Maya Alpha",
      medical_record_number: "MRN-A-100",
      consultation_id: null,
      subject: "Lab Follow-Up",
      thread_status: "Open",
      unread_count: 0,
      last_message_preview: "Thank you, Doctor!",
      created_at: "2026-12-29T09:00:00Z",
      last_message_at: "2026-12-29T10:00:00Z",
      messages: [
        {
          message_id: 10,
          thread_id: 1,
          sender_user_id: 201,
          sender_role: "Patient",
          body: "Thank you, Doctor!",
          is_read: true,
          sent_at: "2026-12-29T10:00:00Z",
        },
      ],
    });
    apiMocks.sendDoctorThreadMessage.mockResolvedValue({
      message_id: 11,
      thread_id: 1,
      sender_user_id: 11,
      sender_role: "Doctor",
      body: "Please continue your medication.",
      is_read: true,
      sent_at: "2026-12-29T10:05:00Z",
    });
  });

  it("renders conversation threads, message history, and sends doctor replies", async () => {
    renderMessaging();

    const replyInput = await screen.findByLabelText("Reply message");
    expect(screen.getAllByText("Thank you, Doctor!").length).toBeGreaterThanOrEqual(2);

    fireEvent.change(replyInput, {
      target: { value: "Please continue your medication." },
    });
    fireEvent.click(screen.getByRole("button", { name: "Send Reply" }));

    await waitFor(() => {
      expect(apiMocks.sendDoctorThreadMessage).toHaveBeenCalledWith(1, {
        body: "Please continue your medication.",
      });
    });
  });
});
