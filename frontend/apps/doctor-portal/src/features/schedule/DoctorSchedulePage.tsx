import type {
  DoctorScheduleResponse,
  DoctorScheduleSlotItem,
  DoctorWorkingHourInput,
} from "@mediconnect/shared-types";
import { StatePanel, StatusBadge, useTenantContext, type BadgeTone } from "@mediconnect/ui";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { doctorApiClient } from "../../lib/api";
import { DoctorAvailabilityManagementSection } from "./DoctorAvailabilityManagementSection";
import {
  WEEKDAY_NAMES,
  buildMonthCalendarCells,
  buildWeekDates,
  formatIsoDate,
  formatReadableDate,
  formatTimeShort,
  getIsoWeekday,
  getViewWindow,
  getWeekdayLabel,
  shiftAnchorDate,
  type ScheduleViewMode,
} from "./scheduleDateUtils";

type RequestStatusFilter = "all" | "pending" | "approved" | "rejected";

function getSlotTone(status: string): BadgeTone {
  const normalized = status.trim().toLowerCase();
  if (normalized === "available") return "success";
  if (normalized === "booked" || normalized === "reserved") return "info";
  if (normalized === "blocked") return "warning";
  return "neutral";
}

function ScheduleSkeleton() {
  return (
    <div role="status" aria-label="Loading doctor schedule" className="space-y-6 animate-pulse">
      <div className="h-28 rounded-xl border border-[#E5EAF0] bg-white p-6" />
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
        {[1, 2, 3, 4, 5].map((item) => (
          <div key={item} className="h-20 rounded-xl border border-[#E5EAF0] bg-white p-4" />
        ))}
      </div>
      <div className="h-72 rounded-xl border border-[#E5EAF0] bg-white p-6" />
    </div>
  );
}

interface SlotRowProps {
  slot: DoctorScheduleSlotItem;
  isUpdating?: boolean;
  onToggleStatus?: (slotId: number, nextStatus: "Available" | "Blocked") => void;
}

function SlotRow({ slot, isUpdating = false, onToggleStatus }: SlotRowProps) {
  const canToggle =
    onToggleStatus && (slot.slot_status === "Available" || slot.slot_status === "Blocked");
  const nextStatus = slot.slot_status === "Available" ? "Blocked" : "Available";

  return (
    <li className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-[#E5EAF0] bg-[#F5F7F9] px-4 py-3">
      <div>
        <p className="text-sm font-semibold text-[#14243A]">
          {formatTimeShort(slot.start_time)} – {formatTimeShort(slot.end_time)}
        </p>
        <p className="text-xs text-[#66758A]">
          {slot.slot_status === "Booked"
            ? "Reserved clinical appointment (patient identity hidden here)"
            : slot.slot_status === "Blocked"
              ? "Blocked time — unavailable for patient booking"
              : slot.slot_status === "Reserved"
                ? "Hold active — pending final confirmation"
                : "Open for patient booking"}
        </p>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        {slot.slot_status === "Booked" && slot.appointment_mode && (
          <StatusBadge tone="neutral">
            {slot.appointment_mode === "Online" ? "Online" : "In-Person"}
          </StatusBadge>
        )}
        <StatusBadge tone={getSlotTone(slot.slot_status)}>{slot.slot_status}</StatusBadge>
        {canToggle && (
          <button
            type="button"
            disabled={isUpdating}
            onClick={() => onToggleStatus(slot.slot_id, nextStatus)}
            className="rounded-md border border-[#CBD5E1] bg-white px-2.5 py-1 text-[11px] font-semibold text-[#14243A] hover:bg-slate-50 disabled:opacity-50"
          >
            {slot.slot_status === "Available" ? "Block Slot" : "Unblock Slot"}
          </button>
        )}
      </div>
    </li>
  );
}

function addMinutesToTime(hhmm: string, minutes: number): string | null {
  const [hStr, mStr] = hhmm.split(":");
  const h = Number(hStr);
  const m = Number(mStr);
  if (Number.isNaN(h) || Number.isNaN(m)) return null;
  const total = h * 60 + m + minutes;
  if (total >= 24 * 60) return null;
  const endH = String(Math.floor(total / 60)).padStart(2, "0");
  const endM = String(total % 60).padStart(2, "0");
  return `${endH}:${endM}`;
}

interface ScheduleContentProps {
  hospitalId: number;
  schedule: DoctorScheduleResponse;
  viewMode: ScheduleViewMode;
  anchorDate: string;
  windowTitle: string;
  onSelectView: (nextView: ScheduleViewMode) => void;
  onSelectAnchorDate: (nextDate: string) => void;
  onShiftRange: (direction: -1 | 1) => void;
  onResetToday: () => void;
  onRefreshSchedule: () => void;
}

function ScheduleContent({
  hospitalId,
  schedule,
  viewMode,
  anchorDate,
  windowTitle,
  onSelectView,
  onSelectAnchorDate,
  onShiftRange,
  onResetToday,
  onRefreshSchedule,
}: ScheduleContentProps) {
  const [requestTab, setRequestTab] = useState<RequestStatusFilter>("all");
  const [showAddSlotForm, setShowAddSlotForm] = useState(false);
  const [newSlotStart, setNewSlotStart] = useState("09:00");
  const [newSlotDuration, setNewSlotDuration] = useState<number>(
    schedule.settings.slot_duration_minutes || 30,
  );
  const [slotActionError, setSlotActionError] = useState<string | null>(null);
  const [editingHours, setEditingHours] = useState(false);
  const [draftHours, setDraftHours] = useState<DoctorWorkingHourInput[]>(() =>
    schedule.working_hours.map((wh) => ({
      day_of_week: wh.day_of_week,
      start_time: formatTimeShort(wh.start_time),
      end_time: formatTimeShort(wh.end_time),
      is_active: wh.is_active,
    })),
  );
  const [hoursError, setHoursError] = useState<string | null>(null);

  const createSlotMutation = useMutation({
    mutationFn: (payload: { slot_date: string; start_time: string; end_time: string }) =>
      doctorApiClient.createDoctorSlot(payload),
    onSuccess: () => {
      setSlotActionError(null);
      setShowAddSlotForm(false);
      onRefreshSchedule();
    },
    onError: (err) => {
      setSlotActionError(
        err instanceof Error ? err.message : "Unable to create slot due to a scheduling conflict.",
      );
    },
  });

  const toggleSlotMutation = useMutation({
    mutationFn: ({
      slotId,
      slotStatus,
    }: {
      slotId: number;
      slotStatus: "Available" | "Blocked";
    }) => doctorApiClient.updateDoctorSlotStatus(slotId, { slot_status: slotStatus }),
    onSuccess: () => {
      setSlotActionError(null);
      onRefreshSchedule();
    },
    onError: (err) => {
      setSlotActionError(
        err instanceof Error ? err.message : "Unable to update slot status.",
      );
    },
  });

  const updateHoursMutation = useMutation({
    mutationFn: (workingHours: DoctorWorkingHourInput[]) =>
      doctorApiClient.updateDoctorWorkingHours({ working_hours: workingHours }),
    onSuccess: () => {
      setHoursError(null);
      setEditingHours(false);
      onRefreshSchedule();
    },
    onError: (err) => {
      setHoursError(
        err instanceof Error ? err.message : "Unable to save weekly working hours.",
      );
    },
  });

  const slotsByDate = useMemo(() => {
    const grouped = new Map<string, DoctorScheduleSlotItem[]>();
    for (const slot of schedule.slots) {
      const existing = grouped.get(slot.slot_date) ?? [];
      existing.push(slot);
      grouped.set(slot.slot_date, existing);
    }
    return grouped;
  }, [schedule.slots]);

  const holidayByDate = useMemo(() => {
    const map = new Map<string, string>();
    for (const h of schedule.holidays) {
      map.set(h.holiday_date, h.holiday_name);
    }
    return map;
  }, [schedule.holidays]);

  const getLeavesForDate = (isoDate: string) =>
    schedule.leaves.filter(
      (leave) => leave.is_active && leave.start_date <= isoDate && leave.end_date >= isoDate,
    );

  const selectedDayWeekday = getIsoWeekday(anchorDate);
  const selectedDayHours = schedule.working_hours.filter(
    (wh) => wh.day_of_week === selectedDayWeekday && wh.is_active,
  );
  const selectedDayBreaks = schedule.breaks.filter(
    (brk) => brk.day_of_week === selectedDayWeekday,
  );
  const selectedDayHoliday = holidayByDate.get(anchorDate) ?? null;
  const selectedDayLeaves = getLeavesForDate(anchorDate);
  const selectedDaySlots = slotsByDate.get(anchorDate) ?? [];

  const weekDates = useMemo(
    () => (viewMode === "weekly" ? buildWeekDates(schedule.date_from) : []),
    [schedule.date_from, viewMode],
  );
  const monthCells = useMemo(
    () =>
      viewMode === "monthly"
        ? buildMonthCalendarCells(schedule.date_from, schedule.date_to)
        : [],
    [schedule.date_from, schedule.date_to, viewMode],
  );

  const approvedLeaves = schedule.leaves;
  const visibleLeaves =
    requestTab === "all" || requestTab === "approved" ? approvedLeaves : [];

  return (
    <div className="space-y-6">
      {/* Header & Navigation */}
      <section className="rounded-xl border border-[#E5EAF0] bg-white p-6 shadow-xs">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <p className="text-xs font-semibold tracking-wider text-[#0B6F70] uppercase">
              Doctor Schedule &amp; Availability
            </p>
            <h2 className="mt-1 text-xl font-bold tracking-tight text-[#14243A]">
              {windowTitle}
            </h2>
            <p className="mt-1 text-xs text-[#66758A]">
              {schedule.hospital_name} &middot; Timezone: {schedule.settings.timezone} &middot;{" "}
              Consultation duration: {schedule.settings.slot_duration_minutes} min &middot; Buffer:{" "}
              {schedule.settings.buffer_minutes} min
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <div
              role="group"
              aria-label="Schedule view mode"
              className="inline-flex rounded-lg border border-[#E5EAF0] bg-[#F5F7F9] p-1"
            >
              {(["daily", "weekly", "monthly"] as const).map((mode) => (
                <button
                  key={mode}
                  type="button"
                  aria-pressed={viewMode === mode}
                  onClick={() => onSelectView(mode)}
                  className={`rounded-md px-3 py-1.5 text-xs font-semibold capitalize transition ${
                    viewMode === mode
                      ? "bg-[#0B6F70] text-white shadow-xs"
                      : "text-[#475569] hover:text-[#14243A]"
                  }`}
                >
                  {mode}
                </button>
              ))}
            </div>

            <div className="flex items-center gap-1.5">
              <button
                type="button"
                onClick={() => onShiftRange(-1)}
                className="rounded-lg border border-[#D4DCE6] bg-white px-2.5 py-1.5 text-xs font-semibold text-[#14243A] hover:bg-slate-50"
              >
                Previous
              </button>
              <button
                type="button"
                onClick={onResetToday}
                className="rounded-lg border border-[#D4DCE6] bg-white px-2.5 py-1.5 text-xs font-semibold text-[#14243A] hover:bg-slate-50"
              >
                Today
              </button>
              <button
                type="button"
                onClick={() => onShiftRange(1)}
                className="rounded-lg border border-[#D4DCE6] bg-white px-2.5 py-1.5 text-xs font-semibold text-[#14243A] hover:bg-slate-50"
              >
                Next
              </button>
            </div>

            <input
              type="date"
              aria-label="Select schedule date"
              value={anchorDate}
              onChange={(event) => {
                if (event.target.value) onSelectAnchorDate(event.target.value);
              }}
              className="rounded-lg border border-[#D4DCE6] bg-white px-2.5 py-1.5 text-xs font-medium text-[#14243A]"
            />
          </div>
        </div>
      </section>

      {/* Summary KPIs */}
      <section aria-label="Schedule window summary" className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
        <div className="rounded-xl border border-[#E5EAF0] bg-white p-4 shadow-xs">
          <p className="text-xs font-medium text-[#66758A]">Available Slots</p>
          <p className="mt-1 text-2xl font-bold text-[#0B6F70]">
            {schedule.summary.available_slots}
          </p>
        </div>
        <div className="rounded-xl border border-[#E5EAF0] bg-white p-4 shadow-xs">
          <p className="text-xs font-medium text-[#66758A]">Booked Slots</p>
          <p className="mt-1 text-2xl font-bold text-[#14243A]">
            {schedule.summary.booked_slots}
          </p>
        </div>
        <div className="rounded-xl border border-[#E5EAF0] bg-white p-4 shadow-xs">
          <p className="text-xs font-medium text-[#66758A]">Blocked Periods</p>
          <p className="mt-1 text-2xl font-bold text-[#C4862D]">
            {schedule.summary.blocked_slots}
          </p>
        </div>
        <div className="rounded-xl border border-[#E5EAF0] bg-white p-4 shadow-xs">
          <p className="text-xs font-medium text-[#66758A]">Hospital Holidays</p>
          <p className="mt-1 text-2xl font-bold text-[#14243A]">
            {schedule.summary.holiday_days}
          </p>
        </div>
        <div className="rounded-xl border border-[#E5EAF0] bg-white p-4 shadow-xs">
          <p className="text-xs font-medium text-[#66758A]">Approved Leaves</p>
          <p className="mt-1 text-2xl font-bold text-[#14243A]">
            {schedule.summary.leave_periods}
          </p>
        </div>
      </section>

      {/* Main View: Daily / Weekly / Monthly */}
      {viewMode === "daily" && (
        <section className="rounded-xl border border-[#E5EAF0] bg-white p-6 shadow-xs">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#E5EAF0] pb-4">
            <div>
              <h3 className="text-base font-semibold text-[#14243A]">
                Daily Slots &amp; Shifts &mdash; {formatReadableDate(anchorDate)}
              </h3>
              <p className="mt-0.5 text-xs text-[#66758A]">
                {selectedDayHours.length > 0
                  ? `Working hours: ${selectedDayHours
                      .map((w) => `${formatTimeShort(w.start_time)}–${formatTimeShort(w.end_time)}`)
                      .join(", ")}`
                  : `No active working hours configured for ${getWeekdayLabel(selectedDayWeekday)}.`}
                {selectedDayBreaks.length > 0
                  ? ` · Breaks: ${selectedDayBreaks
                      .map((b) => `${formatTimeShort(b.start_time)}–${formatTimeShort(b.end_time)}`)
                      .join(", ")}`
                  : ""}
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <span className="rounded-full bg-[#EAF7F5] px-2.5 py-0.5 text-xs font-semibold text-[#0B6F70]">
                {selectedDaySlots.length} {selectedDaySlots.length === 1 ? "slot" : "slots"}
              </span>
              <button
                type="button"
                onClick={() => {
                  setShowAddSlotForm((prev) => !prev);
                  setSlotActionError(null);
                }}
                className="rounded-lg border border-[#0B6F70] bg-white px-3 py-1 text-xs font-semibold text-[#0B6F70] hover:bg-[#EAF7F5]"
              >
                {showAddSlotForm ? "Cancel" : "Add Time Slot"}
              </button>
            </div>
          </div>

          {showAddSlotForm && (
            <div className="mt-4 rounded-xl border border-[#CBD5E1] bg-[#F8FAFC] p-4 space-y-3">
              <div className="flex flex-wrap items-end gap-3">
                <div>
                  <label
                    htmlFor="new-slot-start"
                    className="block text-[11px] font-semibold text-[#14243A]"
                  >
                    Start Time
                  </label>
                  <input
                    id="new-slot-start"
                    type="time"
                    value={newSlotStart}
                    onChange={(e) => setNewSlotStart(e.target.value)}
                    className="mt-1 rounded-lg border border-[#CBD5E1] bg-white px-2.5 py-1.5 text-xs"
                  />
                </div>
                <div>
                  <label
                    htmlFor="new-slot-duration"
                    className="block text-[11px] font-semibold text-[#14243A]"
                  >
                    Consultation Duration
                  </label>
                  <select
                    id="new-slot-duration"
                    value={newSlotDuration}
                    onChange={(e) => setNewSlotDuration(Number(e.target.value))}
                    className="mt-1 rounded-lg border border-[#CBD5E1] bg-white px-2.5 py-1.5 text-xs"
                  >
                    <option value={15}>15 minutes</option>
                    <option value={20}>20 minutes</option>
                    <option value={30}>30 minutes</option>
                    <option value={45}>45 minutes</option>
                    <option value={60}>60 minutes</option>
                  </select>
                </div>
                <button
                  type="button"
                  disabled={createSlotMutation.isPending}
                  onClick={() => {
                    const computedEnd = addMinutesToTime(newSlotStart, newSlotDuration);
                    if (!computedEnd) {
                      setSlotActionError("Slot end time must stay within the same day.");
                      return;
                    }
                    const overlapsLocal = selectedDaySlots.some((s) => {
                      const sStart = formatTimeShort(s.start_time);
                      const sEnd = formatTimeShort(s.end_time);
                      return sStart < computedEnd && sEnd > newSlotStart;
                    });
                    if (overlapsLocal) {
                      setSlotActionError(
                        `Time slot ${newSlotStart}–${computedEnd} overlaps with an existing slot on ${anchorDate}.`,
                      );
                      return;
                    }
                    setSlotActionError(null);
                    createSlotMutation.mutate({
                      slot_date: anchorDate,
                      start_time: `${newSlotStart}:00`,
                      end_time: `${computedEnd}:00`,
                    });
                  }}
                  className="rounded-lg bg-[#0B6F70] px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-[#075557] disabled:opacity-60"
                >
                  {createSlotMutation.isPending ? "Adding..." : "Create Slot"}
                </button>
              </div>
            </div>
          )}

          {slotActionError && (
            <div
              role="alert"
              className="mt-3 rounded-lg border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-xs font-medium text-rose-800"
            >
              {slotActionError}
            </div>
          )}

          {selectedDayHoliday && (
            <div className="mt-4 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-xs font-medium text-amber-900">
              Hospital Holiday: {selectedDayHoliday}. Patient booking is closed on this date.
            </div>
          )}

          {selectedDayLeaves.map((leave) => (
            <div
              key={leave.leave_id}
              className="mt-4 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-xs font-medium text-amber-900"
            >
              Approved Leave ({leave.start_date} to {leave.end_date})
              {leave.leave_reason ? `: ${leave.leave_reason}` : ""}
            </div>
          ))}

          {selectedDaySlots.length === 0 ? (
            <StatePanel
              variant="empty"
              title="No slots scheduled for this date"
              description="No generated appointment slots fall on the selected day."
              className="mt-4"
            />
          ) : (
            <ul className="mt-4 space-y-2.5">
              {selectedDaySlots.map((slot) => (
                <SlotRow
                  key={slot.slot_id}
                  slot={slot}
                  isUpdating={toggleSlotMutation.isPending}
                  onToggleStatus={(slotId, slotStatus) =>
                    toggleSlotMutation.mutate({ slotId, slotStatus })
                  }
                />
              ))}
            </ul>
          )}
        </section>
      )}

      {viewMode === "weekly" && (
        <section className="rounded-xl border border-[#E5EAF0] bg-white p-6 shadow-xs">
          <h3 className="text-base font-semibold text-[#14243A]">Weekly Schedule Overview</h3>
          <p className="mt-0.5 text-xs text-[#66758A]">
            Select any day card to inspect detailed chronological slots.
          </p>

          <div className="mt-4 grid gap-3 md:grid-cols-7">
            {weekDates.map((isoDate) => {
              const dow = getIsoWeekday(isoDate);
              const daySlots = slotsByDate.get(isoDate) ?? [];
              const holidayName = holidayByDate.get(isoDate) ?? null;
              const dayLeaves = getLeavesForDate(isoDate);
              const dayHours = schedule.working_hours.filter(
                (wh) => wh.day_of_week === dow && wh.is_active,
              );
              const availableCount = daySlots.filter((s) => s.slot_status === "Available").length;
              const bookedCount = daySlots.filter((s) => s.slot_status === "Booked").length;
              const blockedCount = daySlots.filter((s) => s.slot_status === "Blocked").length;

              return (
                <button
                  key={isoDate}
                  type="button"
                  onClick={() => {
                    onSelectAnchorDate(isoDate);
                    onSelectView("daily");
                  }}
                  className={`flex flex-col rounded-xl border p-3 text-left transition hover:border-[#0B6F70] ${
                    isoDate === anchorDate
                      ? "border-[#0B6F70] bg-[#EAF7F5]/40"
                      : "border-[#E5EAF0] bg-[#F5F7F9]"
                  }`}
                >
                  <span className="text-xs font-bold text-[#14243A]">
                    {getWeekdayLabel(dow).slice(0, 3)}
                  </span>
                  <span className="text-[11px] text-[#66758A]">{isoDate}</span>

                  <div className="mt-2 space-y-1 text-[11px]">
                    {dayHours.length === 0 ? (
                      <p className="text-slate-400">Off day</p>
                    ) : (
                      dayHours.map((wh) => (
                        <p key={wh.working_hour_id} className="font-medium text-[#14243A]">
                          {formatTimeShort(wh.start_time)}–{formatTimeShort(wh.end_time)}
                        </p>
                      ))
                    )}
                    {holidayName && (
                      <p className="rounded bg-amber-100 px-1.5 py-0.5 font-medium text-amber-900">
                        {holidayName}
                      </p>
                    )}
                    {dayLeaves.length > 0 && (
                      <p className="rounded bg-amber-100 px-1.5 py-0.5 font-medium text-amber-900">
                        On Leave
                      </p>
                    )}
                  </div>

                  <div className="mt-auto pt-3 flex flex-wrap gap-1 text-[10px] font-semibold">
                    <span className="rounded bg-emerald-100 px-1.5 py-0.5 text-emerald-800">
                      {availableCount} open
                    </span>
                    <span className="rounded bg-sky-100 px-1.5 py-0.5 text-sky-900">
                      {bookedCount} booked
                    </span>
                    {blockedCount > 0 && (
                      <span className="rounded bg-amber-100 px-1.5 py-0.5 text-amber-900">
                        {blockedCount} blocked
                      </span>
                    )}
                  </div>
                </button>
              );
            })}
          </div>
        </section>
      )}

      {viewMode === "monthly" && (
        <section className="rounded-xl border border-[#E5EAF0] bg-white p-6 shadow-xs">
          <h3 className="text-base font-semibold text-[#14243A]">Monthly Calendar Overview</h3>
          <p className="mt-0.5 text-xs text-[#66758A]">
            Click any date to inspect chronological daily slots.
          </p>

          <div className="mt-4 grid grid-cols-7 gap-2 text-center text-[11px] font-semibold text-[#66758A]">
            {WEEKDAY_NAMES.map((day) => (
              <div key={day.id}>{day.short}</div>
            ))}
          </div>

          <div className="mt-2 grid grid-cols-7 gap-2">
            {monthCells.map((cellDate, idx) => {
              if (!cellDate) {
                return <div key={`empty-${idx}`} className="min-h-20 rounded-lg bg-slate-50" />;
              }
              const daySlots = slotsByDate.get(cellDate) ?? [];
              const holidayName = holidayByDate.get(cellDate) ?? null;
              const onLeave = getLeavesForDate(cellDate).length > 0;
              const bookedCount = daySlots.filter((s) => s.slot_status === "Booked").length;
              const availableCount = daySlots.filter((s) => s.slot_status === "Available").length;
              const dayNumber = cellDate.split("-")[2] ?? cellDate;

              return (
                <button
                  key={cellDate}
                  type="button"
                  onClick={() => {
                    onSelectAnchorDate(cellDate);
                    onSelectView("daily");
                  }}
                  className={`flex min-h-20 flex-col rounded-lg border p-2 text-left text-xs transition hover:border-[#0B6F70] ${
                    cellDate === anchorDate
                      ? "border-[#0B6F70] bg-[#EAF7F5]/40"
                      : "border-[#E5EAF0] bg-white"
                  }`}
                >
                  <span className="font-semibold text-[#14243A]">{Number(dayNumber)}</span>
                  {holidayName && (
                    <span className="mt-1 truncate rounded bg-amber-100 px-1 py-0.5 text-[10px] font-medium text-amber-900">
                      {holidayName}
                    </span>
                  )}
                  {onLeave && (
                    <span className="mt-1 rounded bg-amber-100 px-1 py-0.5 text-[10px] font-medium text-amber-900">
                      Leave
                    </span>
                  )}
                  {daySlots.length > 0 && (
                    <span className="mt-auto text-[10px] text-[#66758A]">
                      {availableCount} open · {bookedCount} booked
                    </span>
                  )}
                </button>
              );
            })}
          </div>
        </section>
      )}

      {/* Working Hours & Breaks + Holidays/Leave/Requests */}
      <div className="grid gap-6 lg:grid-cols-2">
        <section className="rounded-xl border border-[#E5EAF0] bg-white p-6 shadow-xs">
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div>
              <h3 className="text-base font-semibold text-[#14243A]">
                Working Days, Hours &amp; Breaks
              </h3>
              <p className="mt-1 text-xs text-[#66758A]">
                Manage recurring weekly shifts. Add separate morning and afternoon intervals on the
                same day to configure break periods.
              </p>
            </div>
            <button
              type="button"
              onClick={() => {
                setEditingHours((prev) => !prev);
                setHoursError(null);
              }}
              className="rounded-lg border border-[#CBD5E1] bg-white px-3 py-1.5 text-xs font-semibold text-[#14243A] hover:bg-slate-50"
            >
              {editingHours ? "Cancel Edit" : "Edit Weekly Hours"}
            </button>
          </div>

          {editingHours && (
            <div className="mt-4 space-y-3 rounded-xl border border-[#CBD5E1] bg-[#F8FAFC] p-4">
              {draftHours.map((item, idx) => (
                <div key={idx} className="flex flex-wrap items-center gap-2 text-xs">
                  <select
                    aria-label={`Weekday ${idx + 1}`}
                    value={item.day_of_week}
                    onChange={(e) => {
                      const val = Number(e.target.value);
                      setDraftHours((prev) =>
                        prev.map((row, i) => (i === idx ? { ...row, day_of_week: val } : row)),
                      );
                    }}
                    className="rounded-lg border border-[#CBD5E1] bg-white px-2 py-1.5"
                  >
                    {[1, 2, 3, 4, 5, 6, 7].map((d) => (
                      <option key={d} value={d}>
                        {getWeekdayLabel(d)}
                      </option>
                    ))}
                  </select>
                  <input
                    type="time"
                    aria-label={`Start Time ${idx + 1}`}
                    value={item.start_time.slice(0, 5)}
                    onChange={(e) => {
                      const val = e.target.value;
                      setDraftHours((prev) =>
                        prev.map((row, i) => (i === idx ? { ...row, start_time: val } : row)),
                      );
                    }}
                    className="rounded-lg border border-[#CBD5E1] bg-white px-2 py-1.5"
                  />
                  <span>to</span>
                  <input
                    type="time"
                    aria-label={`End Time ${idx + 1}`}
                    value={item.end_time.slice(0, 5)}
                    onChange={(e) => {
                      const val = e.target.value;
                      setDraftHours((prev) =>
                        prev.map((row, i) => (i === idx ? { ...row, end_time: val } : row)),
                      );
                    }}
                    className="rounded-lg border border-[#CBD5E1] bg-white px-2 py-1.5"
                  />
                  <button
                    type="button"
                    onClick={() => setDraftHours((prev) => prev.filter((_, i) => i !== idx))}
                    className="rounded-md border border-rose-200 bg-rose-50 px-2 py-1 text-[11px] font-semibold text-rose-700"
                  >
                    Remove
                  </button>
                </div>
              ))}

              {hoursError && (
                <p role="alert" className="text-xs font-medium text-rose-700">
                  {hoursError}
                </p>
              )}

              <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                <button
                  type="button"
                  onClick={() =>
                    setDraftHours((prev) => [
                      ...prev,
                      { day_of_week: 1, start_time: "09:00", end_time: "12:00", is_active: true },
                    ])
                  }
                  className="rounded-lg border border-[#0B6F70] bg-white px-3 py-1.5 text-xs font-semibold text-[#0B6F70]"
                >
                  Add Interval
                </button>
                <button
                  type="button"
                  disabled={updateHoursMutation.isPending}
                  onClick={() => {
                    for (const row of draftHours) {
                      if (row.end_time <= row.start_time) {
                        setHoursError(
                          `End time must be after start time on ${getWeekdayLabel(row.day_of_week)}.`,
                        );
                        return;
                      }
                    }
                    setHoursError(null);
                    updateHoursMutation.mutate(
                      draftHours.map((r) => ({
                        day_of_week: r.day_of_week,
                        start_time: r.start_time.length === 5 ? `${r.start_time}:00` : r.start_time,
                        end_time: r.end_time.length === 5 ? `${r.end_time}:00` : r.end_time,
                        is_active: true,
                      })),
                    );
                  }}
                  className="rounded-lg bg-[#1E40AF] px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-[#1E3A8A] disabled:opacity-60"
                >
                  {updateHoursMutation.isPending ? "Saving..." : "Save Weekly Hours"}
                </button>
              </div>
            </div>
          )}

          {schedule.working_hours.length === 0 ? (
            <StatePanel
              variant="empty"
              title="No working hours configured"
              description="Your hospital administrator has not configured recurring working hours yet."
              className="mt-4"
            />
          ) : (
            <ul className="mt-4 space-y-2">
              {schedule.working_hours.map((wh) => (
                <li
                  key={wh.working_hour_id}
                  className="flex items-center justify-between gap-3 rounded-lg border border-[#E5EAF0] bg-[#F5F7F9] px-3.5 py-2.5 text-xs"
                >
                  <div>
                    <span className="font-semibold text-[#14243A]">
                      {getWeekdayLabel(wh.day_of_week)}
                    </span>
                    <span className="ml-2 text-[#66758A]">
                      {formatTimeShort(wh.start_time)} – {formatTimeShort(wh.end_time)}
                    </span>
                  </div>
                  <StatusBadge tone={wh.is_active ? "success" : "neutral"}>
                    {wh.is_active ? "Active" : "Inactive"}
                  </StatusBadge>
                </li>
              ))}
            </ul>
          )}

          {schedule.breaks.length > 0 && (
            <div className="mt-4 rounded-lg border border-[#E5EAF0] bg-[#F5F7F9] p-3.5">
              <p className="text-xs font-semibold tracking-wide text-[#66758A] uppercase">
                Derived Break Periods
              </p>
              <ul className="mt-2 space-y-1 text-xs text-[#14243A]">
                {schedule.breaks.map((brk, index) => (
                  <li key={`${brk.day_of_week}-${index}`}>
                    {getWeekdayLabel(brk.day_of_week)}: {formatTimeShort(brk.start_time)} –{" "}
                    {formatTimeShort(brk.end_time)}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </section>

        <section className="rounded-xl border border-[#E5EAF0] bg-white p-6 shadow-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="text-base font-semibold text-[#14243A]">
                Holidays, Leaves &amp; Schedule Requests
              </h3>
              <p className="mt-1 text-xs text-[#66758A]">
                Active holidays, approved leave periods, and self-service request status.
              </p>
            </div>
          </div>

          {!schedule.request_workflow_supported && (
            <div
              role="note"
              className="mt-4 rounded-lg border border-slate-200 bg-[#F5F7F9] p-3.5 text-xs text-[#475569]"
            >
              <p className="font-semibold text-[#14243A]">
                Leave &amp; Availability Request Submission Pending Schema Authorization
              </p>
              <p className="mt-1 leading-relaxed">{schedule.request_workflow_message}</p>
            </div>
          )}

          <div
            role="tablist"
            aria-label="Leave and request status filter"
            className="mt-4 flex flex-wrap gap-1.5"
          >
            {(
              [
                { id: "all", label: `All (${approvedLeaves.length})` },
                { id: "pending", label: "Pending (0)" },
                { id: "approved", label: `Approved (${approvedLeaves.length})` },
                { id: "rejected", label: "Rejected (0)" },
              ] as const
            ).map((item) => (
              <button
                key={item.id}
                type="button"
                role="tab"
                aria-selected={requestTab === item.id}
                onClick={() => setRequestTab(item.id)}
                className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                  requestTab === item.id
                    ? "bg-[#14243A] text-white"
                    : "border border-[#E5EAF0] bg-white text-[#475569] hover:bg-slate-50"
                }`}
              >
                {item.label}
              </button>
            ))}
          </div>

          {visibleLeaves.length === 0 ? (
            <StatePanel
              variant="empty"
              title={`No ${requestTab === "all" ? "" : `${requestTab} `}leave records`}
              description={
                requestTab === "pending" || requestTab === "rejected"
                  ? "Pending and rejected schedule requests are unavailable until the request workflow migration is authorized."
                  : "No active leave periods overlap the selected date range."
              }
              className="mt-4"
            />
          ) : (
            <ul className="mt-4 space-y-2">
              {visibleLeaves.map((leave) => (
                <li
                  key={leave.leave_id}
                  className="flex items-start justify-between gap-3 rounded-lg border border-[#E5EAF0] bg-[#F5F7F9] px-3.5 py-2.5 text-xs"
                >
                  <div>
                    <p className="font-semibold text-[#14243A]">
                      {leave.start_date === leave.end_date
                        ? leave.start_date
                        : `${leave.start_date} to ${leave.end_date}`}
                    </p>
                    <p className="mt-0.5 text-[#66758A]">
                      {leave.leave_reason ?? "Approved doctor leave"}
                    </p>
                  </div>
                  <StatusBadge tone="success">{leave.approval_status}</StatusBadge>
                </li>
              ))}
            </ul>
          )}

          {schedule.holidays.length > 0 && (
            <div className="mt-5 border-t border-[#E5EAF0] pt-4">
              <p className="text-xs font-semibold tracking-wide text-[#66758A] uppercase">
                Hospital Holidays in Window
              </p>
              <ul className="mt-2 space-y-1.5 text-xs">
                {schedule.holidays.map((holiday) => (
                  <li
                    key={holiday.holiday_id}
                    className="flex items-center justify-between gap-2 rounded-lg bg-amber-50 px-3 py-2 text-amber-900"
                  >
                    <span className="font-semibold">{holiday.holiday_name}</span>
                    <span>{holiday.holiday_date}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </section>
      </div>

      {schedule.request_workflow_supported && (
        <DoctorAvailabilityManagementSection
          hospitalId={hospitalId}
          anchorDate={anchorDate}
          onScheduleAffected={onRefreshSchedule}
        />
      )}
    </div>
  );
}

export function DoctorSchedulePage() {
  const { selectedHospitalId } = useTenantContext();
  const [viewMode, setViewMode] = useState<ScheduleViewMode>("daily");
  const [anchorDate, setAnchorDate] = useState(() => formatIsoDate(new Date()));

  const windowInfo = useMemo(
    () => getViewWindow(anchorDate, viewMode),
    [anchorDate, viewMode],
  );

  const scheduleQuery = useQuery({
    queryKey: [
      "doctor-schedule",
      selectedHospitalId,
      windowInfo.dateFrom,
      windowInfo.dateTo,
    ],
    queryFn: () =>
      doctorApiClient.getDoctorSchedule({
        date_from: windowInfo.dateFrom,
        date_to: windowInfo.dateTo,
      }),
    enabled: selectedHospitalId !== null,
  });

  if (selectedHospitalId === null) {
    return (
      <StatePanel
        variant="empty"
        title="No active hospital selected"
        description="Select a hospital from the workspace selector to view your schedule and availability."
      />
    );
  }

  if (scheduleQuery.isPending) {
    return <ScheduleSkeleton />;
  }

  if (scheduleQuery.isError) {
    const errorMessage =
      scheduleQuery.error instanceof Error
        ? scheduleQuery.error.message
        : "Unable to load your schedule from the server.";
    return (
      <StatePanel
        variant="error"
        title="Could not load doctor schedule"
        description={errorMessage}
        action={
          <button
            type="button"
            onClick={() => void scheduleQuery.refetch()}
            className="rounded-lg bg-[#14243A] px-3.5 py-1.5 text-xs font-semibold text-white transition hover:bg-[#1E3352]"
          >
            Retry
          </button>
        }
      />
    );
  }

  if (!scheduleQuery.data) {
    return (
      <StatePanel
        variant="empty"
        title="Schedule unavailable"
        description="No schedule data was returned for the active hospital."
      />
    );
  }

  return (
    <ScheduleContent
      hospitalId={selectedHospitalId}
      schedule={scheduleQuery.data}
      viewMode={viewMode}
      anchorDate={anchorDate}
      windowTitle={windowInfo.title}
      onSelectView={setViewMode}
      onSelectAnchorDate={setAnchorDate}
      onShiftRange={(dir) => setAnchorDate((curr) => shiftAnchorDate(curr, viewMode, dir))}
      onResetToday={() => setAnchorDate(formatIsoDate(new Date()))}
      onRefreshSchedule={() => {
        void scheduleQuery.refetch();
      }}
    />
  );
}
