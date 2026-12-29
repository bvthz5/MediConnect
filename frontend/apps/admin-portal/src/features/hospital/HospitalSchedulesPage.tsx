import { ApiRequestError } from "@mediconnect/api-client";
import type { HospitalDoctorWorkingHourItem } from "@mediconnect/shared-types";
import { useTenantContext } from "@mediconnect/ui";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo, useState, type FormEvent } from "react";
import { AdminIcon } from "../../components/AdminIcon";
import {
  CardGridSkeleton,
  EmptyState,
  ErrorState,
  FormModal,
  KpiCard,
  PageHeader,
  SegmentedTabs,
  SemanticBadge,
} from "../platform/components/PlatformPrimitives";
import { useToast } from "../platform/components/ToastProvider";
import { HospitalAvailabilityRequestsPanel } from "./HospitalAvailabilityRequestsPanel";
import {
  createHospitalDoctorLeave,
  createHospitalHoliday,
  createHospitalWorkingHour,
  deleteHospitalDoctorLeave,
  deleteHospitalHoliday,
  deleteHospitalWorkingHour,
  fetchHospitalAvailabilityRequests,
  fetchHospitalDoctors,
  fetchHospitalSchedules,
  generateHospitalSlots,
  hospitalKeys,
  updateHospitalWorkingHour,
} from "./hospitalApi";

type ScheduleTab = "weekly" | "monthly" | "leaves_holidays" | "availability_requests";

const WEEKDAYS = [
  { id: 1, short: "Mon", label: "Monday" },
  { id: 2, short: "Tue", label: "Tuesday" },
  { id: 3, short: "Wed", label: "Wednesday" },
  { id: 4, short: "Thu", label: "Thursday" },
  { id: 5, short: "Fri", label: "Friday" },
  { id: 6, short: "Sat", label: "Saturday" },
  { id: 7, short: "Sun", label: "Sunday" },
] as const;

function errMsg(err: unknown, fallback: string): string {
  if (err instanceof ApiRequestError) return err.message;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

function isoDate(d: Date): string {
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

export function HospitalSchedulesPage() {
  const queryClient = useQueryClient();
  const { selectedHospitalId, selectedHospital } = useTenantContext();
  const { pushToast } = useToast();

  const [tab, setTab] = useState<ScheduleTab>("weekly");
  const [doctorFilter, setDoctorFilter] = useState("");
  const [monthCursor, setMonthCursor] = useState(() => {
    const now = new Date();
    return new Date(now.getFullYear(), now.getMonth(), 1);
  });
  const [selectedDay, setSelectedDay] = useState<string | null>(null);

  // Modals
  const [whOpen, setWhOpen] = useState(false);
  const [editingWh, setEditingWh] = useState<HospitalDoctorWorkingHourItem | null>(null);
  const [whDoctorId, setWhDoctorId] = useState("");
  const [whDayOfWeek, setWhDayOfWeek] = useState(1);
  const [whStart, setWhStart] = useState("09:00");
  const [whEnd, setWhEnd] = useState("17:00");
  const [whActive, setWhActive] = useState(true);

  const [leaveOpen, setLeaveOpen] = useState(false);
  const [leaveDoctorId, setLeaveDoctorId] = useState("");
  const [leaveStart, setLeaveStart] = useState(() => isoDate(new Date()));
  const [leaveEnd, setLeaveEnd] = useState(() => isoDate(new Date()));
  const [leaveReason, setLeaveReason] = useState("");

  const [holidayOpen, setHolidayOpen] = useState(false);
  const [holidayDate, setHolidayDate] = useState(() => isoDate(new Date()));
  const [holidayName, setHolidayName] = useState("");

  const [slotOpen, setSlotOpen] = useState(false);
  const [slotDoctorId, setSlotDoctorId] = useState("");
  const [slotStartDate, setSlotStartDate] = useState(() => isoDate(new Date()));
  const [slotEndDate, setSlotEndDate] = useState(() => {
    const d = new Date();
    d.setDate(d.getDate() + 14);
    return isoDate(d);
  });
  const [slotDuration, setSlotDuration] = useState(30);

  const [modalError, setModalError] = useState<string | null>(null);

  const monthStart = useMemo(() => isoDate(monthCursor), [monthCursor]);
  const monthEnd = useMemo(() => {
    const end = new Date(monthCursor.getFullYear(), monthCursor.getMonth() + 1, 0);
    return isoDate(end);
  }, [monthCursor]);

  const scheduleParams: Record<string, string> = {
    date_from: monthStart,
    date_to: monthEnd,
  };
  if (doctorFilter) scheduleParams.doctor_id = doctorFilter;

  const scheduleQuery = useQuery({
    queryKey: hospitalKeys.schedules(selectedHospitalId, scheduleParams),
    queryFn: () => fetchHospitalSchedules(scheduleParams),
    enabled: selectedHospitalId !== null,
  });

  const doctorsQuery = useQuery({
    queryKey: hospitalKeys.doctors(selectedHospitalId, { page: "1", page_size: "100" }),
    queryFn: () => fetchHospitalDoctors({ page: "1", page_size: "100" }),
    enabled: selectedHospitalId !== null,
  });

  const availabilityRequestsQuery = useQuery({
    queryKey: hospitalKeys.availabilityRequests(
      selectedHospitalId,
      doctorFilter ? { doctor_id: Number(doctorFilter) } : {},
    ),
    queryFn: () =>
      fetchHospitalAvailabilityRequests(
        doctorFilter ? { doctor_id: Number(doctorFilter) } : undefined,
      ),
    enabled: selectedHospitalId !== null,
  });

  const openRequestCount =
    (availabilityRequestsQuery.data?.summary.pending_count ?? 0) +
    (availabilityRequestsQuery.data?.summary.emergency_reported_count ?? 0);
  const emergencyCount = availabilityRequestsQuery.data?.summary.emergency_reported_count ?? 0;

  const invalidate = async () => {
    await queryClient.invalidateQueries({ queryKey: ["hospital", selectedHospitalId] });
    await queryClient.invalidateQueries({ queryKey: ["admin-dashboard", selectedHospitalId] });
  };

  const createWhMutation = useMutation({
    mutationFn: createHospitalWorkingHour,
    onSuccess: async () => {
      await invalidate();
      setWhOpen(false);
      pushToast({ tone: "success", title: "Working hours added" });
    },
    onError: (err) => setModalError(errMsg(err, "Unable to save working hours.")),
  });

  const updateWhMutation = useMutation({
    mutationFn: (vars: {
      id: number;
      payload: { day_of_week: number; start_time: string; end_time: string; is_active: boolean };
    }) => updateHospitalWorkingHour(vars.id, vars.payload),
    onSuccess: async () => {
      await invalidate();
      setWhOpen(false);
      setEditingWh(null);
      pushToast({ tone: "success", title: "Working hours updated" });
    },
    onError: (err) => setModalError(errMsg(err, "Unable to update working hours.")),
  });

  const deleteWhMutation = useMutation({
    mutationFn: deleteHospitalWorkingHour,
    onSuccess: async () => {
      await invalidate();
      pushToast({ tone: "success", title: "Working hour removed" });
    },
    onError: (err) =>
      pushToast({ tone: "error", title: "Delete failed", description: errMsg(err, "Error") }),
  });

  const createLeaveMutation = useMutation({
    mutationFn: createHospitalDoctorLeave,
    onSuccess: async () => {
      await invalidate();
      setLeaveOpen(false);
      setLeaveReason("");
      pushToast({ tone: "success", title: "Doctor leave recorded" });
    },
    onError: (err) => setModalError(errMsg(err, "Unable to record leave.")),
  });

  const deleteLeaveMutation = useMutation({
    mutationFn: deleteHospitalDoctorLeave,
    onSuccess: async () => {
      await invalidate();
      pushToast({ tone: "success", title: "Leave entry removed" });
    },
  });

  const createHolidayMutation = useMutation({
    mutationFn: createHospitalHoliday,
    onSuccess: async () => {
      await invalidate();
      setHolidayOpen(false);
      setHolidayName("");
      pushToast({ tone: "success", title: "Hospital holiday added" });
    },
    onError: (err) => setModalError(errMsg(err, "Unable to add hospital holiday.")),
  });

  const deleteHolidayMutation = useMutation({
    mutationFn: deleteHospitalHoliday,
    onSuccess: async () => {
      await invalidate();
      pushToast({ tone: "success", title: "Holiday removed" });
    },
  });

  const generateSlotsMutation = useMutation({
    mutationFn: generateHospitalSlots,
    onSuccess: async (res) => {
      await invalidate();
      setSlotOpen(false);
      pushToast({
        tone: "success",
        title: `Generated ${res.created_count} bookable slots`,
        description:
          res.skipped_count > 0
            ? `${res.skipped_count} existing slot(s) were preserved without duplication.`
            : "Holidays and doctor leaves were automatically respected.",
      });
    },
    onError: (err) => setModalError(errMsg(err, "Unable to generate appointment slots.")),
  });

  const doctors = doctorsQuery.data?.items ?? [];
  const bundle = scheduleQuery.data;
  const workingHours = bundle?.working_hours ?? [];
  const leaves = bundle?.leaves ?? [];
  const holidays = bundle?.holidays ?? [];
  const slots = bundle?.slots ?? [];

  const openAddWorkingHour = (dayId?: number) => {
    setModalError(null);
    setEditingWh(null);
    setWhDoctorId(doctorFilter || (doctors[0] ? String(doctors[0].doctor_id) : ""));
    setWhDayOfWeek(dayId ?? 1);
    setWhStart("09:00");
    setWhEnd("17:00");
    setWhActive(true);
    setWhOpen(true);
  };

  const openEditWorkingHour = (wh: HospitalDoctorWorkingHourItem) => {
    setModalError(null);
    setEditingWh(wh);
    setWhDoctorId(String(wh.doctor_id));
    setWhDayOfWeek(wh.day_of_week);
    setWhStart(wh.start_time.slice(0, 5));
    setWhEnd(wh.end_time.slice(0, 5));
    setWhActive(wh.is_active);
    setWhOpen(true);
  };

  const handleWhSubmit = (e: FormEvent) => {
    e.preventDefault();
    setModalError(null);
    if (whEnd <= whStart) {
      setModalError("End time must be after start time.");
      return;
    }
    if (editingWh) {
      updateWhMutation.mutate({
        id: editingWh.working_hour_id,
        payload: {
          day_of_week: whDayOfWeek,
          start_time: `${whStart}:00`,
          end_time: `${whEnd}:00`,
          is_active: whActive,
        },
      });
    } else {
      if (!whDoctorId) {
        setModalError("Select a doctor first.");
        return;
      }
      createWhMutation.mutate({
        doctor_id: Number(whDoctorId),
        day_of_week: whDayOfWeek,
        start_time: `${whStart}:00`,
        end_time: `${whEnd}:00`,
        is_active: whActive,
      });
    }
  };

  // Monthly calendar cells
  const calendarDays = useMemo(() => {
    const year = monthCursor.getFullYear();
    const month = monthCursor.getMonth();
    const first = new Date(year, month, 1);
    const daysInMonth = new Date(year, month + 1, 0).getDate();
    const leadingBlanks = (first.getDay() + 6) % 7; // Monday = 0
    const cells: Array<{ dateStr: string | null; dayNum: number | null }> = [];
    for (let i = 0; i < leadingBlanks; i++) cells.push({ dateStr: null, dayNum: null });
    for (let d = 1; d <= daysInMonth; d++) {
      cells.push({ dateStr: isoDate(new Date(year, month, d)), dayNum: d });
    }
    return cells;
  }, [monthCursor]);

  const monthLabel = monthCursor.toLocaleDateString(undefined, { month: "long", year: "numeric" });

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Capacity & Rostering"
        title="Doctor Schedules"
        description={`Configure recurring weekly working hours with conflict validation, doctor leaves, holidays, and appointment slots for ${selectedHospital?.hospital_name ?? "this hospital"}.`}
        actions={
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => openAddWorkingHour()}
              className="inline-flex items-center gap-1.5 rounded-lg bg-[#0D7377] px-3.5 py-2 text-xs font-semibold text-white shadow-sm hover:bg-[#0A5C60]"
            >
              <AdminIcon name="plus" className="h-4 w-4" />
              Add Working Hours
            </button>
            <button
              type="button"
              onClick={() => {
                setModalError(null);
                setSlotDoctorId(doctorFilter || (doctors[0] ? String(doctors[0].doctor_id) : ""));
                setSlotOpen(true);
              }}
              className="inline-flex items-center gap-1.5 rounded-lg border border-teal-300 bg-teal-50 px-3.5 py-2 text-xs font-semibold text-teal-900 hover:bg-teal-100"
            >
              <AdminIcon name="calendarCheck" className="h-4 w-4" />
              Generate Slots
            </button>
          </div>
        }
      />

      {scheduleQuery.isLoading ? (
        <CardGridSkeleton count={4} />
      ) : (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <KpiCard
            label="Weekly Shift Blocks"
            value={workingHours.length}
            subtext="Active & paused schedules"
            icon="clock"
            tone="teal"
          />
          <KpiCard
            label="Slots in View"
            value={slots.length}
            subtext={`${slots.filter((s) => s.slot_status === "Available").length} available`}
            icon="calendarCheck"
            tone="success"
          />
          <KpiCard
            label="Doctor Leaves"
            value={leaves.length}
            subtext="Recorded leave windows"
            icon="calendar"
            tone={leaves.length > 0 ? "warning" : "neutral"}
          />
          <KpiCard
            label="Hospital Holidays"
            value={holidays.length}
            subtext="Closure dates configured"
            icon="building"
            tone="neutral"
          />
        </div>
      )}

      {/* Filter & View Switcher */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-200/90 bg-white px-4 py-3">
        <div className="flex flex-wrap items-center gap-3">
          <label htmlFor="sched-doctor-filter" className="text-xs font-semibold text-slate-600">
            Doctor:
          </label>
          <select
            id="sched-doctor-filter"
            name="schedule_doctor_filter"
            value={doctorFilter}
            onChange={(e) => setDoctorFilter(e.target.value)}
            className="rounded-md border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs font-medium text-slate-800 focus:border-teal-600 focus:bg-white focus:outline-none"
          >
            <option value="">All Hospital Doctors</option>
            {doctors.map((d) => (
              <option key={d.doctor_id} value={String(d.doctor_id)}>
                {d.full_name} ({d.doctor_status})
              </option>
            ))}
          </select>
        </div>

        <SegmentedTabs<ScheduleTab>
          ariaLabel="Schedule views"
          activeTab={tab}
          onChange={setTab}
          accent="teal"
          tabs={[
            { id: "weekly", label: "Weekly View", count: workingHours.length, icon: "clock" },
            { id: "monthly", label: "Monthly View", count: slots.length, icon: "calendar" },
            {
              id: "leaves_holidays",
              label: "Leaves & Holidays",
              count: leaves.length + holidays.length,
              icon: "sliders",
            },
            {
              id: "availability_requests",
              label: "Availability Requests",
              count: openRequestCount,
              icon: "alertTriangle",
            },
          ]}
        />
      </div>

      {emergencyCount > 0 && tab !== "availability_requests" && (
        <div
          role="alert"
          className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-rose-300 bg-rose-50 px-4 py-3 text-xs text-rose-900"
        >
          <div>
            <span className="font-bold">Urgent: </span>
            {emergencyCount} doctor emergency unavailability report(s) require affected appointment
            review and resolution.
          </div>
          <button
            type="button"
            onClick={() => setTab("availability_requests")}
            className="rounded-md bg-rose-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-rose-800"
          >
            Review Emergency Alerts
          </button>
        </div>
      )}

      {tab === "availability_requests" && selectedHospitalId !== null ? (
        <HospitalAvailabilityRequestsPanel
          hospitalId={selectedHospitalId}
          doctorFilterId={doctorFilter ? Number(doctorFilter) : undefined}
          onSchedulesUpdated={() => {
            void scheduleQuery.refetch();
          }}
        />
      ) : scheduleQuery.isError ? (
        <ErrorState
          title="Unable to Load Hospital Schedules"
          description={errMsg(scheduleQuery.error, "Failed to fetch schedules.")}
          onRetry={() => void scheduleQuery.refetch()}
        />
      ) : tab === "weekly" ? (
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-7">
          {WEEKDAYS.map((day) => {
            const dayBlocks = workingHours.filter((w) => w.day_of_week === day.id);
            return (
              <div
                key={day.id}
                className="flex flex-col rounded-lg border border-slate-200/90 bg-white shadow-[0_1px_2px_rgba(15,23,42,0.03)]"
              >
                <div className="flex items-center justify-between border-b border-slate-100 bg-[#F4F8F8] px-3 py-2.5">
                  <span className="text-xs font-semibold text-slate-900">{day.label}</span>
                  <button
                    type="button"
                    aria-label={`Add working hours on ${day.label}`}
                    onClick={() => openAddWorkingHour(day.id)}
                    className="rounded p-1 text-teal-700 hover:bg-teal-100/70"
                  >
                    <AdminIcon name="plus" className="h-3.5 w-3.5" />
                  </button>
                </div>
                <div className="flex-1 space-y-2 p-2.5">
                  {dayBlocks.length === 0 ? (
                    <p className="py-4 text-center text-[11px] text-slate-400">No shifts</p>
                  ) : (
                    dayBlocks.map((wh) => (
                      <div
                        key={wh.working_hour_id}
                        className="rounded-md border border-teal-200/70 bg-teal-50/40 p-2.5 text-xs"
                      >
                        <p className="truncate font-semibold text-slate-900">{wh.doctor_name}</p>
                        <p className="mt-0.5 font-mono text-[11px] text-teal-800">
                          {wh.start_time.slice(0, 5)} – {wh.end_time.slice(0, 5)}
                        </p>
                        <div className="mt-2 flex items-center justify-between gap-1">
                          <SemanticBadge tone={wh.is_active ? "success" : "neutral"}>
                            {wh.is_active ? "Active" : "Paused"}
                          </SemanticBadge>
                          <div className="flex gap-1">
                            <button
                              type="button"
                              onClick={() => openEditWorkingHour(wh)}
                              className="rounded px-1.5 py-0.5 text-[11px] font-medium text-slate-600 hover:bg-white hover:text-teal-800"
                            >
                              Edit
                            </button>
                            <button
                              type="button"
                              onClick={() => deleteWhMutation.mutate(wh.working_hour_id)}
                              className="rounded px-1.5 py-0.5 text-[11px] font-medium text-rose-600 hover:bg-rose-50"
                            >
                              Del
                            </button>
                          </div>
                        </div>
                      </div>
                    ))
                  )}
                </div>
              </div>
            );
          })}
        </div>
      ) : tab === "monthly" ? (
        <div className="space-y-4">
          <div className="flex items-center justify-between rounded-lg border border-slate-200 bg-white px-4 py-3">
            <button
              type="button"
              onClick={() =>
                setMonthCursor(
                  (prev) => new Date(prev.getFullYear(), prev.getMonth() - 1, 1),
                )
              }
              className="inline-flex items-center gap-1 rounded-md border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              <AdminIcon name="chevronLeft" className="h-3.5 w-3.5" />
              Prev
            </button>
            <h3 className="text-sm font-semibold text-slate-900">{monthLabel}</h3>
            <button
              type="button"
              onClick={() =>
                setMonthCursor(
                  (prev) => new Date(prev.getFullYear(), prev.getMonth() + 1, 1),
                )
              }
              className="inline-flex items-center gap-1 rounded-md border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              Next
              <AdminIcon name="chevronRight" className="h-3.5 w-3.5" />
            </button>
          </div>

          <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
            <div className="grid min-w-[640px] grid-cols-7 border-b border-slate-200 bg-[#F4F8F8] text-center text-[11px] font-semibold uppercase tracking-wider text-slate-500">
              {WEEKDAYS.map((d) => (
                <div key={d.id} className="py-2">
                  {d.short}
                </div>
              ))}
            </div>
            <div className="grid min-w-[640px] grid-cols-7 divide-x divide-y divide-slate-100">
              {calendarDays.map((cell, idx) => {
                if (!cell.dateStr) {
                  return <div key={`empty-${idx}`} className="min-h-[86px] bg-slate-50/50" />;
                }
                const daySlots = slots.filter((s) => s.slot_date === cell.dateStr);
                const dayHolidays = holidays.filter((h) => h.holiday_date === cell.dateStr);
                const dayLeaves = leaves.filter(
                  (l) => l.start_date <= cell.dateStr! && l.end_date >= cell.dateStr!,
                );
                const isSelected = selectedDay === cell.dateStr;
                return (
                  <button
                    key={cell.dateStr}
                    type="button"
                    onClick={() => setSelectedDay(cell.dateStr)}
                    className={`flex min-h-[86px] flex-col items-start p-2 text-left transition-colors hover:bg-teal-50/40 ${
                      isSelected ? "bg-teal-50/70 ring-2 ring-inset ring-teal-500" : ""
                    }`}
                  >
                    <span className="text-xs font-semibold tabular-nums text-slate-800">
                      {cell.dayNum}
                    </span>
                    <div className="mt-1.5 flex w-full flex-col gap-1">
                      {dayHolidays.map((h) => (
                        <span
                          key={h.holiday_id}
                          className="truncate rounded bg-rose-100 px-1.5 py-0.5 text-[10px] font-medium text-rose-800"
                        >
                          Holiday: {h.holiday_name}
                        </span>
                      ))}
                      {dayLeaves.length > 0 && (
                        <span className="truncate rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-medium text-amber-800">
                          {dayLeaves.length} doctor on leave
                        </span>
                      )}
                      {daySlots.length > 0 && (
                        <span className="truncate rounded bg-teal-100 px-1.5 py-0.5 text-[10px] font-medium text-teal-900">
                          {daySlots.length} slot{daySlots.length === 1 ? "" : "s"}
                        </span>
                      )}
                    </div>
                  </button>
                );
              })}
            </div>
          </div>

          {selectedDay && (
            <div className="rounded-lg border border-slate-200 bg-white p-4">
              <div className="flex items-center justify-between">
                <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-700">
                  Slots on {selectedDay}
                </h4>
                <button
                  type="button"
                  onClick={() => setSelectedDay(null)}
                  className="text-xs text-slate-500 hover:text-slate-800"
                >
                  Close
                </button>
              </div>
              {slots.filter((s) => s.slot_date === selectedDay).length === 0 ? (
                <p className="mt-2 text-xs text-slate-500">
                  No appointment slots generated for this date.
                </p>
              ) : (
                <div className="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
                  {slots
                    .filter((s) => s.slot_date === selectedDay)
                    .map((s) => (
                      <div
                        key={s.slot_id}
                        className="flex items-center justify-between rounded border border-slate-200 px-3 py-2 text-xs"
                      >
                        <div>
                          <p className="font-semibold text-slate-900">{s.doctor_name}</p>
                          <p className="font-mono text-[11px] text-slate-500">
                            {s.start_time.slice(0, 5)} – {s.end_time.slice(0, 5)}
                          </p>
                        </div>
                        <SemanticBadge>{s.slot_status}</SemanticBadge>
                      </div>
                    ))}
                </div>
              )}
            </div>
          )}
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          {/* Doctor Leaves */}
          <div className="rounded-lg border border-slate-200/90 bg-white p-4 shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <div>
                <h3 className="text-sm font-semibold text-slate-900">Doctor Leave Windows</h3>
                <p className="text-xs text-slate-500">Excluded automatically during slot generation</p>
              </div>
              <button
                type="button"
                onClick={() => {
                  setModalError(null);
                  setLeaveDoctorId(doctorFilter || (doctors[0] ? String(doctors[0].doctor_id) : ""));
                  setLeaveOpen(true);
                }}
                className="rounded-md bg-[#0D7377] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#0A5C60]"
              >
                Add Leave
              </button>
            </div>
            {leaves.length === 0 ? (
              <div className="pt-4">
                <EmptyState
                  icon="calendar"
                  title="No doctor leaves recorded"
                  description="Record physician leave periods to prevent slot creation on unavailable dates."
                />
              </div>
            ) : (
              <div className="mt-3 divide-y divide-slate-100">
                {leaves.map((lv) => (
                  <div key={lv.leave_id} className="flex items-center justify-between gap-3 py-2.5">
                    <div className="min-w-0">
                      <p className="text-xs font-semibold text-slate-900">{lv.doctor_name}</p>
                      <p className="font-mono text-[11px] text-slate-500">
                        {lv.start_date} → {lv.end_date}
                      </p>
                      {lv.leave_reason && (
                        <p className="text-xs text-slate-600">{lv.leave_reason}</p>
                      )}
                    </div>
                    <button
                      type="button"
                      onClick={() => deleteLeaveMutation.mutate(lv.leave_id)}
                      className="rounded border border-rose-200 px-2 py-1 text-xs font-medium text-rose-700 hover:bg-rose-50"
                    >
                      Remove
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Hospital Holidays */}
          <div className="rounded-lg border border-slate-200/90 bg-white p-4 shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <div>
                <h3 className="text-sm font-semibold text-slate-900">Hospital Holidays</h3>
                <p className="text-xs text-slate-500">Hospital-wide non-working dates</p>
              </div>
              <button
                type="button"
                onClick={() => {
                  setModalError(null);
                  setHolidayOpen(true);
                }}
                className="rounded-md bg-[#0D7377] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#0A5C60]"
              >
                Add Holiday
              </button>
            </div>
            {holidays.length === 0 ? (
              <div className="pt-4">
                <EmptyState
                  icon="building"
                  title="No hospital holidays configured"
                  description="Add public holidays or hospital closure dates to block automated slot generation."
                />
              </div>
            ) : (
              <div className="mt-3 divide-y divide-slate-100">
                {holidays.map((h) => (
                  <div key={h.holiday_id} className="flex items-center justify-between gap-3 py-2.5">
                    <div>
                      <p className="text-xs font-semibold text-slate-900">{h.holiday_name}</p>
                      <p className="font-mono text-[11px] text-slate-500">{h.holiday_date}</p>
                    </div>
                    <button
                      type="button"
                      onClick={() => deleteHolidayMutation.mutate(h.holiday_id)}
                      className="rounded border border-rose-200 px-2 py-1 text-xs font-medium text-rose-700 hover:bg-rose-50"
                    >
                      Remove
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {/* Working Hour Create/Edit Modal */}
      <FormModal
        open={whOpen}
        title={editingWh ? "Edit Working Hours" : "Add Working Hours"}
        description="Overlapping working-hour windows for the same doctor and weekday are rejected automatically."
        errorMessage={modalError}
        onClose={() => setWhOpen(false)}
      >
        <form onSubmit={handleWhSubmit} className="space-y-4">
          {!editingWh && (
            <div>
              <label htmlFor="wh-doc" className="block text-xs font-medium text-slate-700">
                Doctor *
              </label>
              <select
                id="wh-doc"
                name="working_hour_doctor_id"
                required
                value={whDoctorId}
                onChange={(e) => setWhDoctorId(e.target.value)}
                className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm"
              >
                <option value="">Select doctor...</option>
                {doctors.map((d) => (
                  <option key={d.doctor_id} value={String(d.doctor_id)}>
                    {d.full_name}
                  </option>
                ))}
              </select>
            </div>
          )}
          <div>
            <label htmlFor="wh-dow" className="block text-xs font-medium text-slate-700">
              Day of Week *
            </label>
            <select
              id="wh-dow"
              name="day_of_week"
              value={whDayOfWeek}
              onChange={(e) => setWhDayOfWeek(Number(e.target.value))}
              className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm"
            >
              {WEEKDAYS.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.label}
                </option>
              ))}
            </select>
          </div>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label htmlFor="wh-start" className="block text-xs font-medium text-slate-700">
                Start Time *
              </label>
              <input
                id="wh-start"
                name="start_time"
                type="time"
                required
                value={whStart}
                onChange={(e) => setWhStart(e.target.value)}
                className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label htmlFor="wh-end" className="block text-xs font-medium text-slate-700">
                End Time *
              </label>
              <input
                id="wh-end"
                name="end_time"
                type="time"
                required
                value={whEnd}
                onChange={(e) => setWhEnd(e.target.value)}
                className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
          </div>
          <label htmlFor="wh-active" className="inline-flex items-center gap-2 text-xs font-medium text-slate-700">
            <input
              id="wh-active"
              name="working_hour_is_active"
              type="checkbox"
              checked={whActive}
              onChange={(e) => setWhActive(e.target.checked)}
              className="rounded border-slate-300 text-teal-700"
            />
            Active working block
          </label>
          <div className="flex justify-end gap-2 border-t border-slate-100 pt-4">
            <button
              type="button"
              onClick={() => setWhOpen(false)}
              className="rounded-md border border-slate-300 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={createWhMutation.isPending || updateWhMutation.isPending}
              className="rounded-md bg-[#0D7377] px-4 py-2 text-xs font-semibold text-white hover:bg-[#0A5C60] disabled:opacity-50"
            >
              Save Schedule
            </button>
          </div>
        </form>
      </FormModal>

      {/* Doctor Leave Modal */}
      <FormModal
        open={leaveOpen}
        title="Record Doctor Leave"
        errorMessage={modalError}
        onClose={() => setLeaveOpen(false)}
      >
        <form
          onSubmit={(e) => {
            e.preventDefault();
            setModalError(null);
            if (!leaveDoctorId) {
              setModalError("Select a doctor.");
              return;
            }
            createLeaveMutation.mutate({
              doctor_id: Number(leaveDoctorId),
              start_date: leaveStart,
              end_date: leaveEnd,
              leave_reason: leaveReason.trim() || null,
            });
          }}
          className="space-y-4"
        >
          <div>
            <label htmlFor="lv-doc" className="block text-xs font-medium text-slate-700">
              Doctor *
            </label>
            <select
              id="lv-doc"
              name="leave_doctor_id"
              required
              value={leaveDoctorId}
              onChange={(e) => setLeaveDoctorId(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm"
            >
              <option value="">Select doctor...</option>
              {doctors.map((d) => (
                <option key={d.doctor_id} value={String(d.doctor_id)}>
                  {d.full_name}
                </option>
              ))}
            </select>
          </div>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label htmlFor="lv-start" className="block text-xs font-medium text-slate-700">
                Start Date *
              </label>
              <input
                id="lv-start"
                name="leave_start_date"
                type="date"
                required
                value={leaveStart}
                onChange={(e) => setLeaveStart(e.target.value)}
                className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label htmlFor="lv-end" className="block text-xs font-medium text-slate-700">
                End Date *
              </label>
              <input
                id="lv-end"
                name="leave_end_date"
                type="date"
                required
                value={leaveEnd}
                onChange={(e) => setLeaveEnd(e.target.value)}
                className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
          </div>
          <div>
            <label htmlFor="lv-reason" className="block text-xs font-medium text-slate-700">
              Reason (Optional)
            </label>
            <input
              id="lv-reason"
              name="leave_reason"
              type="text"
              value={leaveReason}
              onChange={(e) => setLeaveReason(e.target.value)}
              placeholder="Annual leave, conference..."
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div className="flex justify-end gap-2 border-t border-slate-100 pt-4">
            <button
              type="button"
              onClick={() => setLeaveOpen(false)}
              className="rounded-md border border-slate-300 px-3.5 py-2 text-xs font-semibold text-slate-700"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={createLeaveMutation.isPending}
              className="rounded-md bg-[#0D7377] px-4 py-2 text-xs font-semibold text-white hover:bg-[#0A5C60]"
            >
              Save Leave
            </button>
          </div>
        </form>
      </FormModal>

      {/* Holiday Modal */}
      <FormModal
        open={holidayOpen}
        title="Add Hospital Holiday"
        errorMessage={modalError}
        onClose={() => setHolidayOpen(false)}
      >
        <form
          onSubmit={(e) => {
            e.preventDefault();
            setModalError(null);
            createHolidayMutation.mutate({
              holiday_date: holidayDate,
              holiday_name: holidayName.trim(),
            });
          }}
          className="space-y-4"
        >
          <div>
            <label htmlFor="hol-date" className="block text-xs font-medium text-slate-700">
              Holiday Date *
            </label>
            <input
              id="hol-date"
              name="holiday_date"
              type="date"
              required
              value={holidayDate}
              onChange={(e) => setHolidayDate(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label htmlFor="hol-name" className="block text-xs font-medium text-slate-700">
              Holiday Name *
            </label>
            <input
              id="hol-name"
              name="holiday_name"
              type="text"
              required
              placeholder="e.g. National Health Day"
              value={holidayName}
              onChange={(e) => setHolidayName(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div className="flex justify-end gap-2 border-t border-slate-100 pt-4">
            <button
              type="button"
              onClick={() => setHolidayOpen(false)}
              className="rounded-md border border-slate-300 px-3.5 py-2 text-xs font-semibold text-slate-700"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={createHolidayMutation.isPending}
              className="rounded-md bg-[#0D7377] px-4 py-2 text-xs font-semibold text-white hover:bg-[#0A5C60]"
            >
              Add Holiday
            </button>
          </div>
        </form>
      </FormModal>

      {/* Generate Slots Modal */}
      <FormModal
        open={slotOpen}
        title="Generate Appointment Slots"
        description="Creates bookable UTC slots from active weekly working hours while automatically skipping holidays, doctor leaves, and existing slots."
        errorMessage={modalError}
        onClose={() => setSlotOpen(false)}
      >
        <form
          onSubmit={(e) => {
            e.preventDefault();
            setModalError(null);
            if (!slotDoctorId) {
              setModalError("Select a doctor.");
              return;
            }
            generateSlotsMutation.mutate({
              doctor_id: Number(slotDoctorId),
              start_date: slotStartDate,
              end_date: slotEndDate,
              slot_duration_minutes: slotDuration,
            });
          }}
          className="space-y-4"
        >
          <div>
            <label htmlFor="slot-doc" className="block text-xs font-medium text-slate-700">
              Doctor *
            </label>
            <select
              id="slot-doc"
              name="slot_doctor_id"
              required
              value={slotDoctorId}
              onChange={(e) => setSlotDoctorId(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm"
            >
              <option value="">Select doctor...</option>
              {doctors.map((d) => (
                <option key={d.doctor_id} value={String(d.doctor_id)}>
                  {d.full_name}
                </option>
              ))}
            </select>
          </div>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label htmlFor="slot-start" className="block text-xs font-medium text-slate-700">
                From Date *
              </label>
              <input
                id="slot-start"
                name="slot_start_date"
                type="date"
                required
                value={slotStartDate}
                onChange={(e) => setSlotStartDate(e.target.value)}
                className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label htmlFor="slot-end" className="block text-xs font-medium text-slate-700">
                To Date (max 60 days) *
              </label>
              <input
                id="slot-end"
                name="slot_end_date"
                type="date"
                required
                value={slotEndDate}
                onChange={(e) => setSlotEndDate(e.target.value)}
                className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
          </div>
          <div>
            <label htmlFor="slot-dur" className="block text-xs font-medium text-slate-700">
              Slot Duration (minutes)
            </label>
            <select
              id="slot-dur"
              name="slot_duration_minutes"
              value={slotDuration}
              onChange={(e) => setSlotDuration(Number(e.target.value))}
              className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm"
            >
              <option value={15}>15 minutes</option>
              <option value={20}>20 minutes</option>
              <option value={30}>30 minutes</option>
              <option value={45}>45 minutes</option>
              <option value={60}>60 minutes</option>
            </select>
          </div>
          <div className="flex justify-end gap-2 border-t border-slate-100 pt-4">
            <button
              type="button"
              onClick={() => setSlotOpen(false)}
              className="rounded-md border border-slate-300 px-3.5 py-2 text-xs font-semibold text-slate-700"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={generateSlotsMutation.isPending}
              className="rounded-md bg-[#0D7377] px-4 py-2 text-xs font-semibold text-white hover:bg-[#0A5C60] disabled:opacity-50"
            >
              {generateSlotsMutation.isPending ? "Generating..." : "Generate Slots"}
            </button>
          </div>
        </form>
      </FormModal>
    </div>
  );
}
