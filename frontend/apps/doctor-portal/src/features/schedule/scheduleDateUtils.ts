export type ScheduleViewMode = "daily" | "weekly" | "monthly";

export const WEEKDAY_NAMES: ReadonlyArray<{ id: number; short: string; label: string }> = [
  { id: 1, short: "Mon", label: "Monday" },
  { id: 2, short: "Tue", label: "Tuesday" },
  { id: 3, short: "Wed", label: "Wednesday" },
  { id: 4, short: "Thu", label: "Thursday" },
  { id: 5, short: "Fri", label: "Friday" },
  { id: 6, short: "Sat", label: "Saturday" },
  { id: 7, short: "Sun", label: "Sunday" },
];

export function formatIsoDate(date: Date): string {
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

export function parseIsoDate(value: string): Date {
  const [yStr, mStr, dStr] = value.split("-");
  const year = Number.parseInt(yStr ?? "", 10);
  const month = Number.parseInt(mStr ?? "", 10);
  const day = Number.parseInt(dStr ?? "", 10);
  if (!Number.isFinite(year) || !Number.isFinite(month) || !Number.isFinite(day)) {
    return new Date();
  }
  return new Date(year, month - 1, day);
}

export function addDays(iso: string, deltaDays: number): string {
  const d = parseIsoDate(iso);
  d.setDate(d.getDate() + deltaDays);
  return formatIsoDate(d);
}

export function getIsoWeekday(iso: string): number {
  const day = parseIsoDate(iso).getDay();
  return day === 0 ? 7 : day;
}

export function getWeekdayLabel(dayOfWeek: number): string {
  return WEEKDAY_NAMES.find((item) => item.id === dayOfWeek)?.label ?? `Day ${dayOfWeek}`;
}

export function formatTimeShort(raw: string): string {
  const parts = raw.split(":");
  const hh = parts[0] ?? "00";
  const mm = parts[1] ?? "00";
  return `${hh.padStart(2, "0")}:${mm.padStart(2, "0")}`;
}

export function formatReadableDate(iso: string): string {
  const d = parseIsoDate(iso);
  return d.toLocaleDateString(undefined, {
    weekday: "short",
    year: "numeric",
    month: "short",
    day: "numeric",
  });
}

export function getViewWindow(
  anchorIso: string,
  view: ScheduleViewMode,
): { dateFrom: string; dateTo: string; title: string } {
  const anchor = parseIsoDate(anchorIso);
  if (view === "daily") {
    return {
      dateFrom: anchorIso,
      dateTo: anchorIso,
      title: anchor.toLocaleDateString(undefined, {
        weekday: "long",
        year: "numeric",
        month: "long",
        day: "numeric",
      }),
    };
  }

  if (view === "weekly") {
    const dow = getIsoWeekday(anchorIso);
    const mondayIso = addDays(anchorIso, -(dow - 1));
    const sundayIso = addDays(mondayIso, 6);
    return {
      dateFrom: mondayIso,
      dateTo: sundayIso,
      title: `${parseIsoDate(mondayIso).toLocaleDateString(undefined, {
        month: "short",
        day: "numeric",
      })} – ${parseIsoDate(sundayIso).toLocaleDateString(undefined, {
        month: "short",
        day: "numeric",
        year: "numeric",
      })}`,
    };
  }

  const firstOfMonth = new Date(anchor.getFullYear(), anchor.getMonth(), 1);
  const lastOfMonth = new Date(anchor.getFullYear(), anchor.getMonth() + 1, 0);
  return {
    dateFrom: formatIsoDate(firstOfMonth),
    dateTo: formatIsoDate(lastOfMonth),
    title: firstOfMonth.toLocaleDateString(undefined, {
      month: "long",
      year: "numeric",
    }),
  };
}

export function shiftAnchorDate(
  anchorIso: string,
  view: ScheduleViewMode,
  direction: -1 | 1,
): string {
  if (view === "daily") return addDays(anchorIso, direction);
  if (view === "weekly") return addDays(anchorIso, direction * 7);
  const anchor = parseIsoDate(anchorIso);
  return formatIsoDate(new Date(anchor.getFullYear(), anchor.getMonth() + direction, 1));
}

export function buildWeekDates(dateFromIso: string): string[] {
  return Array.from({ length: 7 }, (_, index) => addDays(dateFromIso, index));
}

export function buildMonthCalendarCells(
  dateFromIso: string,
  dateToIso: string,
): Array<string | null> {
  const firstDow = getIsoWeekday(dateFromIso);
  const leadingEmpty = firstDow - 1;
  const totalDays = parseIsoDate(dateToIso).getDate();
  const cells: Array<string | null> = Array.from({ length: leadingEmpty }, () => null);
  for (let day = 1; day <= totalDays; day += 1) {
    const d = parseIsoDate(dateFromIso);
    d.setDate(day);
    cells.push(formatIsoDate(d));
  }
  while (cells.length % 7 !== 0) {
    cells.push(null);
  }
  return cells;
}
