import { describe, expect, it } from "vitest";
import { addBreak, problemWith, toPeriods, toWeek, weeklyMinutes } from "./week";

const PERIODS = [
  { weekday: "monday" as const, start_time: "09:00:00", end_time: "13:00:00" },
  { weekday: "monday" as const, start_time: "14:00:00", end_time: "18:00:00" },
  { weekday: "sunday" as const, start_time: "10:00:00", end_time: "12:00:00" },
];

describe("weekly hours", () => {
  it("survives the way to the editor and back", () => {
    const week = toWeek(PERIODS);
    expect(week.monday).toHaveLength(2);
    expect(week.tuesday).toEqual([]);
    expect(weeklyMinutes(week)).toBe(10 * 60);
    expect(toPeriods(week)[0]).toEqual({
      weekday: "monday",
      start_time: "09:00",
      end_time: "13:00",
    });
  });

  it("finds the same problems as the server", () => {
    expect(problemWith([{ start: "09:00", end: "18:00" }])).toBeNull();
    expect(problemWith([{ start: "09:00", end: "" }])).toMatch(/both/);
    expect(problemWith([{ start: "18:00", end: "09:00" }])).toMatch(/after/);
    expect(
      problemWith([
        { start: "13:00", end: "18:00" },
        { start: "09:00", end: "13:00" },
      ]),
    ).toMatch(/touch/);
  });

  it("puts a break into the middle", () => {
    expect(addBreak([{ start: "09:00", end: "18:00" }])).toEqual([
      { start: "09:00", end: "13:00" },
      { start: "14:00", end: "18:00" },
    ]);
    const short = [{ start: "09:00", end: "10:00" }];
    expect(addBreak(short)).toBe(short);
  });
});
