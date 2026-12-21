import { ApiRequestError } from "@mediconnect/api-client";
import type { HospitalPreferencesUpdateRequest } from "@mediconnect/shared-types";
import { useTenantContext } from "@mediconnect/ui";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useState, type FormEvent } from "react";
import { adminApiClient } from "../../../lib/api";
import {
  fetchHospitalPreferences,
  hospitalKeys,
  updateHospitalPreferences,
} from "../../hospital/hospitalApi";

const WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"] as const;
type Weekday = (typeof WEEKDAYS)[number];

const DEFAULT_PREFS: HospitalPreferencesUpdateRequest = {
  timezone: "UTC",
  locale: "en-US",
  date_format: "YYYY-MM-DD",
  opening_time: "08:00",
  closing_time: "20:00",
  working_days: ["Mon", "Tue", "Wed", "Thu", "Fri"],
  default_slot_minutes: 30,
  max_advance_days: 30,
  cancellation_window_hours: 24,
  allow_online_booking: true,
  allow_waiting_list: true,
  buffer_minutes: 0,
  reminder_24h_enabled: true,
  reminder_1h_enabled: true,
  waiting_list_alerts_enabled: true,
  session_idle_minutes: 30,
  primary_color: "#06272E",
  accent_color: "#0D9488",
};

export function HospitalPreferencesPanel() {
  const { selectedHospitalId } = useTenantContext();
  const queryClient = useQueryClient();

  const hasApiSupport = typeof adminApiClient.getHospitalPreferences === "function";

  const [form, setForm] = useState<HospitalPreferencesUpdateRequest>(DEFAULT_PREFS);
  const [baseline, setBaseline] = useState<HospitalPreferencesUpdateRequest>(DEFAULT_PREFS);
  const [saveMessage, setSaveMessage] = useState<string | null>(null);
  const [saveError, setSaveError] = useState<string | null>(null);

  const prefsQuery = useQuery({
    queryKey: hospitalKeys.preferences(selectedHospitalId),
    queryFn: fetchHospitalPreferences,
    enabled: hasApiSupport && selectedHospitalId !== null,
    retry: false,
  });

  useEffect(() => {
    if (prefsQuery.data) {
      const next: HospitalPreferencesUpdateRequest = {
        timezone: prefsQuery.data.timezone,
        locale: prefsQuery.data.locale,
        date_format: prefsQuery.data.date_format,
        opening_time: prefsQuery.data.opening_time,
        closing_time: prefsQuery.data.closing_time,
        working_days: Array.isArray(prefsQuery.data.working_days)
          ? prefsQuery.data.working_days
          : DEFAULT_PREFS.working_days,
        default_slot_minutes: prefsQuery.data.default_slot_minutes,
        max_advance_days: prefsQuery.data.max_advance_days,
        cancellation_window_hours: prefsQuery.data.cancellation_window_hours,
        allow_online_booking: prefsQuery.data.allow_online_booking,
        allow_waiting_list: prefsQuery.data.allow_waiting_list,
        buffer_minutes: prefsQuery.data.buffer_minutes,
        reminder_24h_enabled: prefsQuery.data.reminder_24h_enabled,
        reminder_1h_enabled: prefsQuery.data.reminder_1h_enabled,
        waiting_list_alerts_enabled: prefsQuery.data.waiting_list_alerts_enabled,
        session_idle_minutes: prefsQuery.data.session_idle_minutes,
        primary_color: prefsQuery.data.primary_color,
        accent_color: prefsQuery.data.accent_color,
      };
      setForm(next);
      setBaseline(next);
    }
  }, [prefsQuery.data]);

  const isDirty = useMemo(
    () => JSON.stringify(form) !== JSON.stringify(baseline),
    [form, baseline],
  );

  const saveMutation = useMutation({
    mutationFn: (payload: HospitalPreferencesUpdateRequest) => updateHospitalPreferences(payload),
    onSuccess: (updated) => {
      queryClient.setQueryData(hospitalKeys.preferences(selectedHospitalId), updated);
      const next: HospitalPreferencesUpdateRequest = {
        timezone: updated.timezone,
        locale: updated.locale,
        date_format: updated.date_format,
        opening_time: updated.opening_time,
        closing_time: updated.closing_time,
        working_days: updated.working_days,
        default_slot_minutes: updated.default_slot_minutes,
        max_advance_days: updated.max_advance_days,
        cancellation_window_hours: updated.cancellation_window_hours,
        allow_online_booking: updated.allow_online_booking,
        allow_waiting_list: updated.allow_waiting_list,
        buffer_minutes: updated.buffer_minutes,
        reminder_24h_enabled: updated.reminder_24h_enabled,
        reminder_1h_enabled: updated.reminder_1h_enabled,
        waiting_list_alerts_enabled: updated.waiting_list_alerts_enabled,
        session_idle_minutes: updated.session_idle_minutes,
        primary_color: updated.primary_color,
        accent_color: updated.accent_color,
      };
      setForm(next);
      setBaseline(next);
      setSaveError(null);
      setSaveMessage("Operational, scheduling, notification, and regional preferences saved.");
    },
    onError: (err) => {
      setSaveMessage(null);
      setSaveError(
        err instanceof ApiRequestError ? err.message : "Unable to save hospital preferences.",
      );
    },
  });

  if (!hasApiSupport) {
    return null;
  }

  const toggleDay = (day: Weekday) => {
    setForm((prev) => {
      const exists = prev.working_days.includes(day);
      const next = exists
        ? prev.working_days.filter((d) => d !== day)
        : [...prev.working_days, day];
      return { ...prev, working_days: next.length > 0 ? next : prev.working_days };
    });
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    setSaveMessage(null);
    setSaveError(null);
    if (form.closing_time <= form.opening_time) {
      setSaveError("Closing time must be after opening time.");
      return;
    }
    saveMutation.mutate(form);
  };

  return (
    <form
      onSubmit={handleSubmit}
      className="space-y-6 rounded-2xl border border-[#E5EAF1] bg-white p-6 shadow-xs"
    >
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-4">
        <div>
          <h2 className="text-base font-semibold text-[#14213D]">
            Operational, Scheduling &amp; Regional Preferences
          </h2>
          <p className="mt-0.5 text-xs text-[#64748B]">
            Configure operating hours, appointment rules, notifications, security timeout, branding,
            and regional settings.
          </p>
        </div>
        {isDirty && (
          <span className="rounded-full bg-amber-50 px-3 py-1 text-xs font-semibold text-amber-800">
            Unsaved preference changes
          </span>
        )}
      </div>

      {saveMessage && (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs font-medium text-emerald-900">
          {saveMessage}
        </div>
      )}
      {saveError && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs font-medium text-rose-900">
          {saveError}
        </div>
      )}

      <div className="grid gap-6 md:grid-cols-2">
        {/* Operating Hours */}
        <div className="space-y-3 rounded-xl border border-slate-200/80 p-4">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-600">
            Operating Hours
          </h3>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label htmlFor="pref-opening-time" className="block text-xs font-medium text-slate-700">
                Opening Time
              </label>
              <input
                id="pref-opening-time"
                name="opening_time"
                type="time"
                value={form.opening_time}
                onChange={(e) => setForm((f) => ({ ...f, opening_time: e.target.value }))}
                className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
              />
            </div>
            <div>
              <label htmlFor="pref-closing-time" className="block text-xs font-medium text-slate-700">
                Closing Time
              </label>
              <input
                id="pref-closing-time"
                name="closing_time"
                type="time"
                value={form.closing_time}
                onChange={(e) => setForm((f) => ({ ...f, closing_time: e.target.value }))}
                className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
              />
            </div>
          </div>
          <div>
            <span className="block text-xs font-medium text-slate-700">Working Days</span>
            <div className="mt-1.5 flex flex-wrap gap-1.5">
              {WEEKDAYS.map((day) => {
                const active = (form.working_days ?? []).includes(day);
                return (
                  <button
                    key={day}
                    type="button"
                    onClick={() => toggleDay(day)}
                    className={`rounded-md border px-2.5 py-1 text-xs font-medium ${
                      active
                        ? "border-teal-600 bg-teal-50 text-teal-900"
                        : "border-slate-200 bg-white text-slate-600"
                    }`}
                  >
                    {day}
                  </button>
                );
              })}
            </div>
          </div>
        </div>

        {/* Appointment & Scheduling Rules */}
        <div className="space-y-3 rounded-xl border border-slate-200/80 p-4">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-600">
            Appointment &amp; Scheduling Rules
          </h3>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label htmlFor="pref-default-slot-minutes" className="block text-xs font-medium text-slate-700">
                Default Slot (min)
              </label>
              <input
                id="pref-default-slot-minutes"
                name="default_slot_minutes"
                type="number"
                min={10}
                max={120}
                value={form.default_slot_minutes}
                onChange={(e) =>
                  setForm((f) => ({ ...f, default_slot_minutes: Number(e.target.value) || 30 }))
                }
                className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
              />
            </div>
            <div>
              <label htmlFor="pref-buffer-minutes" className="block text-xs font-medium text-slate-700">
                Buffer (min)
              </label>
              <input
                id="pref-buffer-minutes"
                name="buffer_minutes"
                type="number"
                min={0}
                max={60}
                value={form.buffer_minutes}
                onChange={(e) =>
                  setForm((f) => ({ ...f, buffer_minutes: Number(e.target.value) || 0 }))
                }
                className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
              />
            </div>
            <div>
              <label htmlFor="pref-max-advance-days" className="block text-xs font-medium text-slate-700">
                Max Advance (days)
              </label>
              <input
                id="pref-max-advance-days"
                name="max_advance_days"
                type="number"
                min={1}
                max={365}
                value={form.max_advance_days}
                onChange={(e) =>
                  setForm((f) => ({ ...f, max_advance_days: Number(e.target.value) || 30 }))
                }
                className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
              />
            </div>
            <div>
              <label htmlFor="pref-cancellation-window-hours" className="block text-xs font-medium text-slate-700">
                Cancel Notice (hrs)
              </label>
              <input
                id="pref-cancellation-window-hours"
                name="cancellation_window_hours"
                type="number"
                min={0}
                max={168}
                value={form.cancellation_window_hours}
                onChange={(e) =>
                  setForm((f) => ({
                    ...f,
                    cancellation_window_hours: Number(e.target.value) || 0,
                  }))
                }
                className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
              />
            </div>
          </div>
          <div className="flex flex-wrap gap-4 pt-1 text-xs">
            <label htmlFor="pref-allow-online-booking" className="flex items-center gap-2">
              <input
                id="pref-allow-online-booking"
                name="allow_online_booking"
                type="checkbox"
                checked={form.allow_online_booking}
                onChange={(e) => setForm((f) => ({ ...f, allow_online_booking: e.target.checked }))}
              />
              Allow Online Telehealth
            </label>
            <label htmlFor="pref-allow-waiting-list" className="flex items-center gap-2">
              <input
                id="pref-allow-waiting-list"
                name="allow_waiting_list"
                type="checkbox"
                checked={form.allow_waiting_list}
                onChange={(e) => setForm((f) => ({ ...f, allow_waiting_list: e.target.checked }))}
              />
              Enable Waiting List
            </label>
          </div>
        </div>

        {/* Notifications & Security */}
        <div className="space-y-3 rounded-xl border border-slate-200/80 p-4">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-600">
            Notifications &amp; Security
          </h3>
          <div className="space-y-2 text-xs">
            <label htmlFor="pref-reminder-24h" className="flex items-center gap-2">
              <input
                id="pref-reminder-24h"
                name="reminder_24h_enabled"
                type="checkbox"
                checked={form.reminder_24h_enabled}
                onChange={(e) => setForm((f) => ({ ...f, reminder_24h_enabled: e.target.checked }))}
              />
              Send 24-hour appointment reminders
            </label>
            <label htmlFor="pref-reminder-1h" className="flex items-center gap-2">
              <input
                id="pref-reminder-1h"
                name="reminder_1h_enabled"
                type="checkbox"
                checked={form.reminder_1h_enabled}
                onChange={(e) => setForm((f) => ({ ...f, reminder_1h_enabled: e.target.checked }))}
              />
              Send 1-hour appointment reminders
            </label>
            <label htmlFor="pref-waiting-list-alerts" className="flex items-center gap-2">
              <input
                id="pref-waiting-list-alerts"
                name="waiting_list_alerts_enabled"
                type="checkbox"
                checked={form.waiting_list_alerts_enabled}
                onChange={(e) =>
                  setForm((f) => ({ ...f, waiting_list_alerts_enabled: e.target.checked }))
                }
              />
              Notify waiting list patients when slots open
            </label>
          </div>
          <div>
            <label htmlFor="pref-session-idle-minutes" className="block text-xs font-medium text-slate-700">
              Idle Session Timeout (minutes)
            </label>
            <input
              id="pref-session-idle-minutes"
              name="session_idle_minutes"
              type="number"
              min={5}
              max={240}
              value={form.session_idle_minutes}
              onChange={(e) =>
                setForm((f) => ({ ...f, session_idle_minutes: Number(e.target.value) || 30 }))
              }
              className="mt-1 w-32 rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
            />
          </div>
        </div>

        {/* Regional & Branding */}
        <div className="space-y-3 rounded-xl border border-slate-200/80 p-4">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-600">
            Regional Settings &amp; Branding
          </h3>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label htmlFor="pref-timezone" className="block text-xs font-medium text-slate-700">
                Timezone
              </label>
              <select
                id="pref-timezone"
                name="timezone"
                value={form.timezone}
                onChange={(e) => setForm((f) => ({ ...f, timezone: e.target.value }))}
                className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
              >
                <option value="UTC">UTC</option>
                <option value="Asia/Kolkata">Asia/Kolkata</option>
                <option value="America/New_York">America/New_York</option>
                <option value="Europe/London">Europe/London</option>
                <option value="Asia/Singapore">Asia/Singapore</option>
              </select>
            </div>
            <div>
              <label htmlFor="pref-date-format" className="block text-xs font-medium text-slate-700">
                Date Format
              </label>
              <select
                id="pref-date-format"
                name="date_format"
                value={form.date_format}
                onChange={(e) =>
                  setForm((f) => ({
                    ...f,
                    date_format: e.target.value as "YYYY-MM-DD" | "DD/MM/YYYY" | "MM/DD/YYYY",
                  }))
                }
                className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
              >
                <option value="YYYY-MM-DD">YYYY-MM-DD</option>
                <option value="DD/MM/YYYY">DD/MM/YYYY</option>
                <option value="MM/DD/YYYY">MM/DD/YYYY</option>
              </select>
            </div>
            <div>
              <label htmlFor="pref-primary-color" className="block text-xs font-medium text-slate-700">
                Primary Brand Hex
              </label>
              <input
                id="pref-primary-color"
                name="primary_color"
                type="text"
                value={form.primary_color}
                onChange={(e) => setForm((f) => ({ ...f, primary_color: e.target.value }))}
                className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 font-mono text-xs"
              />
            </div>
            <div>
              <label htmlFor="pref-accent-color" className="block text-xs font-medium text-slate-700">
                Accent Brand Hex
              </label>
              <input
                id="pref-accent-color"
                name="accent_color"
                type="text"
                value={form.accent_color}
                onChange={(e) => setForm((f) => ({ ...f, accent_color: e.target.value }))}
                className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 font-mono text-xs"
              />
            </div>
          </div>
        </div>
      </div>

      <div className="flex justify-end gap-2 border-t border-slate-100 pt-4">
        <button
          type="button"
          disabled={!isDirty || saveMutation.isPending}
          onClick={() => {
            setForm(baseline);
            setSaveError(null);
            setSaveMessage(null);
          }}
          className="rounded-xl border border-[#E5EAF1] bg-white px-4 py-2 text-xs font-semibold text-[#14213D] hover:bg-slate-50 disabled:opacity-50"
        >
          Cancel
        </button>
        <button
          type="submit"
          disabled={saveMutation.isPending}
          className="rounded-xl bg-[#06272E] px-4 py-2 text-xs font-semibold text-white hover:bg-[#0B3C47] disabled:opacity-60"
        >
          {saveMutation.isPending ? "Saving Preferences..." : "Save Preferences"}
        </button>
      </div>
    </form>
  );
}
