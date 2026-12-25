import { describe, expect, it } from "vitest";
import {
  addDays,
  clockLabel,
  durationLabel,
  friendlyDay,
  minutesOnDay,
  nowIn,
  periodLabel,
  shortDay,
  timeLabel,
} from "./time";

describe("business time", () => {
  it("shows the clock of the business, not of the browser", () => {
    expect(timeLabel("2027-01-04T10:00:00+05:30")).toBe("10:00 AM");
    expect(shortDay("2027-01-04")).toBe("Mon 4 Jan");
  });

  it("knows the current day in the business time zone", () => {
    const lateEvening = new Date("2026-12-31T20:00:00Z");
    expect(nowIn("Asia/Kolkata", lateEvening)).toBe("2027-01-01T01:30");
    expect(nowIn("America/New_York", lateEvening)).toBe("2026-12-31T15:00");
  });

  it("labels midnight and noon correctly", () => {
    expect(["00:00", "09:05", "12:00", "23:59"].map(clockLabel)).toEqual([
      "12:00 AM",
      "9:05 AM",
      "12:00 PM",
      "11:59 PM",
    ]);
  });

  it("counts days across months, years and leap days", () => {
    expect(addDays("2026-12-31", 1)).toBe("2027-01-01");
    expect(addDays("2028-03-01", -1)).toBe("2028-02-29");
  });

  it("uses friendly names near today", () => {
    expect(friendlyDay("2026-12-25", "2026-12-24")).toBe("Tomorrow");
    expect(friendlyDay("2027-01-04", "2026-12-24")).toBe("Mon 4 Jan 2027");
  });

  it("keeps planner blocks inside the day", () => {
    expect(minutesOnDay("2027-01-04T09:30:00+05:30", "2027-01-04")).toBe(570);
    expect(minutesOnDay("2027-01-03T22:00:00+05:30", "2027-01-04")).toBe(0);
    expect(minutesOnDay("2027-01-05T00:00:00+05:30", "2027-01-04")).toBe(1440);
  });

  it("describes durations and periods", () => {
    expect([45, 60, 90].map(durationLabel)).toEqual(["45 min", "1 h", "1 h 30 min"]);
    expect(periodLabel("2027-01-04T00:00:00+05:30", "2027-01-05T00:00:00+05:30")).toBe(
      "Mon 4 Jan 2027, all day",
    );
    expect(periodLabel("2027-01-04T00:00:00+05:30", "2027-01-07T00:00:00+05:30")).toBe(
      "Mon 4 Jan 2027 to Wed 6 Jan 2027",
    );
    expect(periodLabel("2027-01-04T09:00:00+05:30", "2027-01-04T13:00:00+05:30")).toBe(
      "Mon 4 Jan 2027, 9:00 AM to 1:00 PM",
    );
  });
});
