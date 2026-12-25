import type { Weekday, WorkingPeriod } from "../api/types";
import { minutesOf } from "./time";

export const WEEKDAYS: Weekday[] = [
  "monday",
  "tuesday",
  "wednesday",
  "thursday",
  "friday",
  "saturday",
  "sunday",
];

export type Hours = { start: string; end: string };
export type Week = Record<Weekday, Hours[]>;

export function toWeek(periods: WorkingPeriod[]): Week {
  const week = Object.fromEntries(WEEKDAYS.map((day) => [day, [] as Hours[]])) as Week;
  for (const { weekday, start_time, end_time } of periods) {
    week[weekday].push({ start: start_time.slice(0, 5), end: end_time.slice(0, 5) });
  }
  for (const day of WEEKDAYS) week[day].sort((a, b) => a.start.localeCompare(b.start));
  return week;
}

export function toPeriods(week: Week): WorkingPeriod[] {
  return WEEKDAYS.flatMap((weekday) =>
    week[weekday].map(({ start, end }) => ({ weekday, start_time: start, end_time: end })),
  );
}

/** What is wrong with the hours of one day, in words for the admin. */
export function problemWith(hours: Hours[]): string | null {
  if (hours.some(({ start, end }) => !start || !end)) return "Fill in both times.";
  if (hours.some(({ start, end }) => end <= start)) return "The end must be after the start.";
  const sorted = [...hours].sort((a, b) => a.start.localeCompare(b.start));
  const touching = sorted.some((item, index) => {
    const before = sorted[index - 1];
    return before !== undefined && item.start <= before.end;
  });
  return touching ? "These times overlap or touch. Join them, or leave a break." : null;
}

const toClock = (minutes: number) =>
  `${String(Math.floor(minutes / 60)).padStart(2, "0")}:${String(minutes % 60).padStart(2, "0")}`;

/** Splits the last period around a one-hour break in its middle, on the half hour. */
export function addBreak(hours: Hours[]): Hours[] {
  const last = hours.at(-1);
  if (!last || problemWith(hours)) return hours;
  const start = minutesOf(last.start);
  const end = minutesOf(last.end);
  if (end - start < 120) return hours;
  const middle = Math.round((start + end) / 2 / 30) * 30;
  return [
    ...hours.slice(0, -1),
    { start: last.start, end: toClock(middle - 30) },
    { start: toClock(middle + 30), end: last.end },
  ];
}

export function weeklyMinutes(week: Week): number {
  return WEEKDAYS.flatMap((day) => week[day]).reduce(
    (sum, { start, end }) => sum + Math.max(0, minutesOf(end) - minutesOf(start)),
    0,
  );
}
