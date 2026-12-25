/** Jobs of a provider who cannot come: somebody else takes them, or the customer moves them. */
import { useMutation } from "@tanstack/react-query";
import { type ReactNode, useState } from "react";
import { api } from "../../api/client";
import { useSave, useSettings } from "../../api/hooks";
import type { HandoverOutcome, JobHandover } from "../../api/types";
import { count } from "../../lib/format";
import { dayOf, friendlyDay, nowIn, timeLabel } from "../../lib/time";
import { Dialog } from "../../ui/Dialog";
import { ErrorNote } from "../../ui/Form";
import { Button, Tag } from "../../ui/parts";
import { toast } from "../../ui/Toasts";

type Problem = Exclude<HandoverOutcome, "given">;

const OUTCOMES: Record<Problem, { tone: string; tag: string; note: string }> = {
  asked: {
    tone: "amber",
    tag: "Customer chooses a new time",
    note: "Nobody else is free then. The customer gets an email and chooses a new time on the booking page. You can also move the booking yourself.",
  },
  call: {
    tone: "red",
    tag: "Please call the customer",
    note: 'Nobody else is free then, and the email "New time needed" is switched off. Call the customer, or switch it on under Emails, Wording.',
  },
  nobody: {
    tone: "red",
    tag: "Nobody does this service",
    note: "No other provider does this service, so the customer has no time to choose from and is not asked. Add the service to another provider first, or cancel the booking.",
  },
};
const PROBLEMS = Object.keys(OUTCOMES) as Problem[];

/** What happens to each job, shown before anything is saved. */
export function Handovers({ jobs }: { jobs: JobHandover[] }) {
  const today = dayOf(nowIn(useSettings().timezone));
  return (
    <>
      <ul className="plain-list">
        {jobs.map((job) => (
          <li key={job.reference}>
            <span>
              <strong>
                {friendlyDay(dayOf(job.starts_at), today)}, {timeLabel(job.starts_at)}
              </strong>
              <small>
                {job.service}, {job.reference}
              </small>
            </span>
            {job.outcome === "given" ? (
              <Tag tone="green">{job.new_provider} takes it</Tag>
            ) : (
              <Tag tone={OUTCOMES[job.outcome].tone}>{OUTCOMES[job.outcome].tag}</Tag>
            )}
          </li>
        ))}
      </ul>
      {PROBLEMS.filter((outcome) => jobs.some((job) => job.outcome === outcome)).map((outcome) => (
        <p key={outcome} className="note">
          <strong>{OUTCOMES[outcome].tag}:</strong> {OUTCOMES[outcome].note}
        </p>
      ))}
    </>
  );
}

export function resultOf(jobs: JobHandover[]): string {
  const number = (outcome: HandoverOutcome) => jobs.filter((job) => job.outcome === outcome).length;
  const given = number("given");
  const asked = number("asked");
  const open = number("call") + number("nobody");
  return [
    given > 0 && `${count(given, "job")} given to a colleague.`,
    asked > 0 && `${count(asked, "customer")} asked to choose a new time.`,
    open > 0 && `${count(open, "job")} still ${open === 1 ? "needs" : "need"} you.`,
  ]
    .filter(Boolean)
    .join(" ");
}

/**
 * Two steps for a change to a provider: if it leaves jobs behind, first show what happens to
 * them, and save only then. `preview` asks the server, `save` receives the jobs for its message.
 */
export function useHandover(
  preview: () => Promise<JobHandover[]>,
  save: { mutate: (jobs: JobHandover[]) => void },
) {
  const [jobs, setJobs] = useState<JobHandover[]>([]);
  const check = useMutation({
    mutationFn: preview,
    onSuccess: (found) => (found.length > 0 ? setJobs(found) : save.mutate([])),
  });
  return { jobs, check, goBack: () => setJobs([]) };
}

export function HandoverDialog({
  title,
  jobs,
  confirm,
  busy,
  error,
  onConfirm,
  onBack,
}: {
  title: ReactNode;
  jobs: JobHandover[];
  confirm: string;
  busy: boolean;
  error: unknown;
  onConfirm: () => void;
  onBack: () => void;
}) {
  return (
    <Dialog
      title={title}
      onClose={onBack}
      footer={
        <>
          <Button onClick={onBack}>Go back</Button>
          <Button look="main" busy={busy} onClick={onConfirm}>
            {confirm}
          </Button>
        </>
      }
    >
      <p>When you save, this happens to them:</p>
      <Handovers jobs={jobs} />
      <ErrorNote error={error} />
    </Dialog>
  );
}

/** Tries again: somebody may be free by now. `path` is the provider's address in the API. */
export function SolveJobs({ path }: { path: string }) {
  const [open, setOpen] = useState<JobHandover[]>([]);
  const solve = useSave(
    () => api<JobHandover[]>("POST", `${path}/solve-jobs`),
    (jobs) => {
      // What an admin has to do is too important for a message that disappears.
      setOpen(jobs.filter(({ outcome }) => outcome === "call" || outcome === "nobody"));
      toast(
        jobs.every((job) => job.outcome === "asked")
          ? "Nobody else is free at that time. The customer has an email to choose a new one."
          : resultOf(jobs),
      );
    },
  );
  return (
    <>
      <button
        type="button"
        className="text-button"
        disabled={solve.isPending}
        onClick={() => solve.mutate(undefined)}
      >
        Solve now
      </button>
      <ErrorNote error={solve.error} />
      {open.length > 0 && (
        <Dialog
          title={`${count(open.length, "job")} still ${open.length === 1 ? "needs" : "need"} you`}
          onClose={() => setOpen([])}
          footer={<Button onClick={() => setOpen([])}>Close</Button>}
        >
          <Handovers jobs={open} />
        </Dialog>
      )}
    </>
  );
}
