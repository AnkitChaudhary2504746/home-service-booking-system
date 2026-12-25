/**
 * Dates and times as the business sees them.
 *
 * The API sends local business time, such as "2027-01-04T10:00:00+05:30". Its first 16 letters
 * are the clock on the wall there, and that is what we show. Turning it into a JavaScript Date
 * would show the browser's time zone instead, which is wrong for an admin who travels.
 */

/** "2027-01-04" */
export type Day = string;
/** "10:00" */
export type Clock = string;

export const dayOf = (moment: string): Day => moment.slice(0, 10);
export const clockOf = (moment: string): Clock => moment.slice(11, 16);

/** Noon in UTC, so that no time zone can move it to another day. */
const asDate = (day: Day) => new Date(`${day}T12:00:00Z`);

function formatter(options: Intl.DateTimeFormatOptions) {
  const format = new Intl.DateTimeFormat("en-GB", { ...options, timeZone: "UTC" });
  return (day: Day) => format.format(asDate(day)).replace(",", "");
}

/** "Mon 4 Jan" */
export const shortDay = formatter({ weekday: "short", day: "numeric", month: "short" });
/** "Monday 4 January" */
export const longDay = formatter({ weekday: "long", day: "numeric", month: "long" });
/** "Mon 4 Jan 2027" */
export const fullDay = formatter({
  weekday: "short",
  day: "numeric",
  month: "short",
  year: "numeric",
});
export const weekdayName = formatter({ weekday: "short" });
export const dayAndMonth = formatter({ day: "numeric", month: "short" });

/** "14:30" becomes "2:30 PM" */
export function clockLabel(clock: Clock): string {
  const [hours = 0, minutes = 0] = clock.split(":").map(Number);
  const half = hours < 12 ? "AM" : "PM";
  return `${hours % 12 || 12}:${String(minutes).padStart(2, "0")} ${half}`;
}

export const timeLabel = (moment: string) => clockLabel(clockOf(moment));

export function addDays(day: Day, count: number): Day {
  const date = asDate(day);
  date.setUTCDate(date.getUTCDate() + count);
  return date.toISOString().slice(0, 10);
}

export const minutesOf = (clock: Clock) => {
  const [hours = 0, minutes = 0] = clock.split(":").map(Number);
  return hours * 60 + minutes;
};

/** Minutes after midnight on `day`, limited to that day. Used to place things on the planner. */
export function minutesOnDay(moment: string, day: Day): number {
  if (dayOf(moment) < day) return 0;
  if (dayOf(moment) > day) return 24 * 60;
  return minutesOf(clockOf(moment));
}

/** The current moment on the business's wall clock, such as "2027-01-04T10:00". */
export function nowIn(timeZone: string, now = new Date()): string {
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  }).formatToParts(now);
  const get = (type: string) => parts.find((part) => part.type === type)?.value ?? "";
  return `${get("year")}-${get("month")}-${get("day")}T${get("hour")}:${get("minute")}`;
}

/** "Today", "Tomorrow", "Yesterday" or "Mon 4 Jan" (with the year if it is another one) */
export function friendlyDay(day: Day, today: Day): string {
  if (day === today) return "Today";
  if (day === addDays(today, 1)) return "Tomorrow";
  if (day === addDays(today, -1)) return "Yesterday";
  return day.slice(0, 4) === today.slice(0, 4) ? shortDay(day) : fullDay(day);
}

/** 90 becomes "1 h 30 min" */
export function durationLabel(minutes: number): string {
  const hours = Math.floor(minutes / 60);
  const rest = minutes % 60;
  return [hours && `${hours} h`, (rest || !hours) && `${rest} min`].filter(Boolean).join(" ");
}

/** "Mon 4 Jan, 9:00 AM to 1:00 PM"; whole days are shown without times. */
export function periodLabel(start: string, end: string): string {
  if (clockOf(start) === "00:00" && clockOf(end) === "00:00") {
    const lastDay = addDays(dayOf(end), -1);
    return dayOf(start) === lastDay
      ? `${fullDay(lastDay)}, all day`
      : `${fullDay(dayOf(start))} to ${fullDay(lastDay)}`;
  }
  return dayOf(start) === dayOf(end)
    ? `${fullDay(dayOf(start))}, ${timeLabel(start)} to ${timeLabel(end)}`
    : `${fullDay(dayOf(start))}, ${timeLabel(start)} to ${fullDay(dayOf(end))}, ${timeLabel(end)}`;
}
