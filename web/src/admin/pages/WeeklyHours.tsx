import { Coffee, Copy, Trash2 } from "lucide-react";
import { useState } from "react";
import { api } from "../../api/client";
import { useSave } from "../../api/hooks";
import type { JobHandover, Weekday, WeeklySchedule } from "../../api/types";
import { count } from "../../lib/format";
import { durationLabel } from "../../lib/time";
import {
  addBreak,
  type Hours,
  problemWith,
  toPeriods,
  toWeek,
  type Week,
  WEEKDAYS,
  weeklyMinutes,
} from "../../lib/week";
import { UnsavedGuard } from "../../ui/Confirm";
import { ErrorNote, Switch } from "../../ui/Form";
import { Button } from "../../ui/parts";
import { toast } from "../../ui/Toasts";
import { HandoverDialog, resultOf, useHandover } from "../booking/handover";

const USUAL: Hours[] = [{ start: "09:00", end: "18:00" }];
const title = (day: Weekday) => day.charAt(0).toUpperCase() + day.slice(1);

type Props = { path: string; schedule: WeeklySchedule; readOnly: boolean };

export function WeeklyHours({ path, schedule, readOnly }: Props) {
  const saved = toWeek(schedule.working_hours);
  const [edited, setEdited] = useState<Week | null>(null);
  const week = edited ?? saved;
  const changed = JSON.stringify(week) !== JSON.stringify(saved);
  const hasProblem = WEEKDAYS.some((day) => problemWith(week[day]));
  const body = { working_hours: toPeriods(week) };
  const save = useSave(
    (_: JobHandover[]) => api<WeeklySchedule>("PUT", path, { body }),
    (_, handedOver) => {
      setEdited(null);
      goBack();
      toast(`Working hours saved. ${resultOf(handedOver)}`.trim());
    },
  );
  const { jobs, check, goBack } = useHandover(
    () => api<JobHandover[]>("POST", `${path}/preview`, { body }),
    save,
  );
  const change = (day: Weekday, hours: Hours[]) => setEdited({ ...week, [day]: hours });
  const copyToWorkingDays = (from: Weekday) => {
    const hours = week[from];
    const working = WEEKDAYS.filter((day) => week[day].length > 0);
    // With only one day filled in, "everywhere" most likely means Monday to Friday.
    const targets = working.length > 1 ? working : WEEKDAYS.slice(0, 5);
    setEdited({ ...week, ...Object.fromEntries(targets.map((day) => [day, [...hours]])) });
  };

  return (
    <section className="card">
      <div className="card-head">
        <h2>Weekly hours</h2>
        <p className="muted">
          {weeklyMinutes(week) > 0
            ? `${durationLabel(weeklyMinutes(week))} a week`
            : "Without hours, nobody can book them."}
        </p>
      </div>
      <ul className="week">
        {WEEKDAYS.map((day) => {
          const hours = week[day];
          const problem = problemWith(hours);
          return (
            <li key={day}>
              <Switch
                label={title(day)}
                checked={hours.length > 0}
                disabled={readOnly}
                onChange={(on) => change(day, on ? USUAL : [])}
              />
              {hours.length === 0 ? (
                <span className="muted week-off">Day off</span>
              ) : (
                <div className="week-hours">
                  {hours.map((item, index) => {
                    const set = (part: Partial<Hours>) =>
                      change(
                        day,
                        hours.map((other, at) => (at === index ? { ...other, ...part } : other)),
                      );
                    return (
                      // Periods have no identity of their own; their position is all there is.
                      <div key={index} className="week-period">
                        <input
                          type="time"
                          aria-label={`${title(day)} from`}
                          aria-invalid={problem ? true : undefined}
                          disabled={readOnly}
                          value={item.start}
                          onChange={(event) => set({ start: event.target.value })}
                        />
                        <span>to</span>
                        <input
                          type="time"
                          aria-label={`${title(day)} until`}
                          aria-invalid={problem ? true : undefined}
                          disabled={readOnly}
                          value={item.end}
                          onChange={(event) => set({ end: event.target.value })}
                        />
                        {hours.length > 1 && !readOnly && (
                          <button
                            type="button"
                            className="icon-button"
                            title="Remove these hours"
                            onClick={() =>
                              change(
                                day,
                                hours.filter((_, at) => at !== index),
                              )
                            }
                          >
                            <Trash2 aria-hidden />
                            <span className="visually-hidden">Remove these hours</span>
                          </button>
                        )}
                      </div>
                    );
                  })}
                  {problem && (
                    <p className="field-note field-error" role="alert">
                      {problem}
                    </p>
                  )}
                </div>
              )}
              {hours.length > 0 && !readOnly && (
                <div className="week-tools">
                  <Button
                    look="quiet"
                    icon={<Coffee aria-hidden />}
                    onClick={() => change(day, addBreak(hours))}
                    disabled={addBreak(hours) === hours}
                  >
                    Add break
                  </Button>
                  <Button
                    look="quiet"
                    icon={<Copy aria-hidden />}
                    title={`Use the hours of ${title(day)} on every working day`}
                    onClick={() => copyToWorkingDays(day)}
                  >
                    Copy to all
                  </Button>
                </div>
              )}
            </li>
          );
        })}
      </ul>
      <ErrorNote error={check.error ?? save.error} />
      {jobs.length > 0 && (
        <HandoverDialog
          title={`${count(jobs.length, "job")} outside the new hours`}
          jobs={jobs}
          confirm="Save hours"
          busy={save.isPending}
          error={save.error}
          onConfirm={() => save.mutate(jobs)}
          onBack={goBack}
        />
      )}
      {changed && (
        <div className="save-bar">
          <span>Not saved yet</span>
          <Button onClick={() => setEdited(null)}>Undo changes</Button>
          <Button
            look="main"
            busy={check.isPending || save.isPending}
            disabled={hasProblem}
            onClick={() => check.mutate()}
          >
            Save hours
          </Button>
        </div>
      )}
      <UnsavedGuard when={changed} />
    </section>
  );
}
