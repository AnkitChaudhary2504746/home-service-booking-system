import { useMutation } from "@tanstack/react-query";
import { Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import { api } from "../../api/client";
import { useGet, useSave, useSettings } from "../../api/hooks";
import type { JobHandover, Page, TimeOff, TimeOffCreated } from "../../api/types";
import { count } from "../../lib/format";
import { addDays, dayOf, nowIn, periodLabel } from "../../lib/time";
import { Confirm } from "../../ui/Confirm";
import { Dialog } from "../../ui/Dialog";
import { ErrorNote, Field, fieldError, Form, Switch } from "../../ui/Form";
import { Button, Loaded, Tag } from "../../ui/parts";
import { toast } from "../../ui/Toasts";
import { Handovers, resultOf, SolveJobs } from "../booking/handover";

/** `path` is the provider's address in the API. */
export function TimeOffCard({
  path,
  name,
  readOnly,
}: {
  path: string;
  name: string;
  readOnly: boolean;
}) {
  const [adding, setAdding] = useState(false);
  const [removing, setRemoving] = useState<TimeOff | null>(null);
  const timeOff = useGet<Page<TimeOff>>(`${path}/time-off`, { limit: 100 });
  const remove = useSave(
    (item: TimeOff) => api<void>("DELETE", `${path}/time-off/${item.id}`),
    () => {
      toast("Time off removed.");
      setRemoving(null);
    },
  );

  return (
    <section className="card">
      <div className="card-head">
        <h2>Time off</h2>
        {!readOnly && (
          <Button icon={<Plus aria-hidden />} onClick={() => setAdding(true)}>
            Add time off
          </Button>
        )}
      </div>
      <Loaded query={timeOff} rows={2}>
        {({ items }) =>
          items.length === 0 ? (
            <p className="muted">Nothing planned.</p>
          ) : (
            <ul className="plain-list">
              {items.map((item) => (
                <li key={item.id}>
                  <span>
                    <strong>{item.reason || "Time off"}</strong>
                    <small>{periodLabel(item.starts_at, item.ends_at)}</small>
                    {item.open_jobs.length > 0 && (
                      <span className="time-off-jobs">
                        <Tag tone="red">
                          {count(item.open_jobs.length, "job")} {item.open_jobs.length === 1 ? "needs" : "need"} a
                          new time
                        </Tag>
                        {!readOnly && <SolveJobs path={path} />}
                      </span>
                    )}
                  </span>
                  {!readOnly && (
                    <button
                      type="button"
                      className="icon-button"
                      onClick={() => setRemoving(item)}
                    >
                      <Trash2 aria-hidden />
                      <span className="visually-hidden">Remove {item.reason || "time off"}</span>
                    </button>
                  )}
                </li>
              ))}
            </ul>
          )
        }
      </Loaded>
      {adding && (
        <TimeOffForm
          path={path}
          name={name}
          onClose={() => setAdding(false)}
        />
      )}
      {removing && (
        <Confirm
          title="Remove this time off?"
          confirm="Remove time off"
          busy={remove.isPending}
          error={remove.error}
          onConfirm={() => remove.mutate(removing)}
          onClose={() => {
            remove.reset();
            setRemoving(null);
          }}
        >
          <p>
            {periodLabel(removing.starts_at, removing.ends_at)}. Customers can book {name} in this
            time again.
          </p>
        </Confirm>
      )}
    </section>
  );
}

/** Two steps when there are jobs in this time: first see what happens to them, then save. */
function TimeOffForm({
  path,
  name,
  onClose,
}: {
  path: string;
  name: string;
  onClose: () => void;
}) {
  const today = dayOf(nowIn(useSettings().timezone));
  const [wholeDays, setWholeDays] = useState(true);
  const [form, setForm] = useState({
    firstDay: today,
    lastDay: today,
    start: "09:00",
    end: "13:00",
    reason: "",
  });
  const [jobs, setJobs] = useState<JobHandover[]>([]);
  const set = (part: Partial<typeof form>) => setForm({ ...form, ...part });
  const body = {
    starts_at: wholeDays ? `${form.firstDay}T00:00` : `${form.firstDay}T${form.start}`,
    ends_at: wholeDays ? `${addDays(form.lastDay, 1)}T00:00` : `${form.firstDay}T${form.end}`,
    reason: form.reason,
  };
  const save = useSave(
    () => api<TimeOffCreated>("POST", `${path}/time-off`, { body }),
    (saved) => {
      toast(`Time off saved. ${resultOf(saved.jobs)}`.trim());
      onClose();
    },
  );
  const check = useMutation({
    mutationFn: () => api<JobHandover[]>("POST", `${path}/time-off/preview`, { body }),
    onSuccess: (found) => (found.length > 0 ? setJobs(found) : save.mutate(undefined)),
  });
  const error = check.error ?? save.error;
  const complete =
    form.firstDay && (wholeDays ? form.lastDay >= form.firstDay : form.end > form.start);

  if (jobs.length > 0) {
    return (
      <Dialog
        title={`${name} has ${count(jobs.length, "job")} in this time`}
        onClose={onClose}
        footer={
          <>
            <Button onClick={() => setJobs([])}>Go back</Button>
            <Button look="main" busy={save.isPending} onClick={() => save.mutate(undefined)}>
              Save time off
            </Button>
          </>
        }
      >
        <p>When you save the time off, this happens:</p>
        <Handovers jobs={jobs} />
        <ErrorNote error={save.error} />
      </Dialog>
    );
  }

  return (
    <Dialog
      title="Add time off"
      onClose={onClose}
      footer={
        <>
          <Button onClick={onClose}>Close without saving</Button>
          <Button
            look="main"
            type="submit"
            form="time-off"
            busy={check.isPending || save.isPending}
            disabled={!complete}
          >
            Add time off
          </Button>
        </>
      }
    >
      <Form
        id="time-off"
        className="form form-grid"
        onSubmit={() => complete && check.mutate()}
        error={error}
      >
        <div className="field-wide">
          <Switch label="Whole days" checked={wholeDays} onChange={setWholeDays} />
        </div>
        <Field label={wholeDays ? "First day" : "Day"} error={fieldError(error, "starts_at")}>
          {(props) => (
            <input
              {...props}
              type="date"
              value={form.firstDay}
              onChange={(event) => {
                const firstDay = event.target.value;
                set({ firstDay, lastDay: form.lastDay < firstDay ? firstDay : form.lastDay });
              }}
            />
          )}
        </Field>
        {wholeDays ? (
          <Field label="Last day" error={fieldError(error, "ends_at")}>
            {(props) => (
              <input
                {...props}
                type="date"
                min={form.firstDay}
                value={form.lastDay}
                onChange={(event) => set({ lastDay: event.target.value })}
              />
            )}
          </Field>
        ) : (
          <div className="field-pair">
            <Field label="From">
              {(props) => (
                <input
                  {...props}
                  type="time"
                  value={form.start}
                  onChange={(event) => set({ start: event.target.value })}
                />
              )}
            </Field>
            <Field label="Until" error={fieldError(error, "ends_at")}>
              {(props) => (
                <input
                  {...props}
                  type="time"
                  value={form.end}
                  onChange={(event) => set({ end: event.target.value })}
                />
              )}
            </Field>
          </div>
        )}
        <Field label="Reason" optional hint="Only your team sees this." wide>
          {(props) => (
            <input
              {...props}
              type="text"
              maxLength={200}
              value={form.reason}
              onChange={(event) => set({ reason: event.target.value })}
            />
          )}
        </Field>
      </Form>
    </Dialog>
  );
}
