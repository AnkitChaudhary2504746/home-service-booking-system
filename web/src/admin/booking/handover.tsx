/** Jobs of a provider who cannot come: somebody else takes them, or the customer moves them. */
import { api } from "../../api/client";
import { useSave, useSettings } from "../../api/hooks";
import type { JobHandover } from "../../api/types";
import { count } from "../../lib/format";
import { dayOf, friendlyDay, nowIn, timeLabel } from "../../lib/time";
import { ErrorNote } from "../../ui/Form";
import { Tag } from "../../ui/parts";
import { toast } from "../../ui/Toasts";

/** What happens to each job, shown before anything is saved. */
export function Handovers({ jobs }: { jobs: JobHandover[] }) {
  const today = dayOf(nowIn(useSettings().timezone));
  const asked = jobs.filter((job) => !job.new_provider).length;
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
            {job.new_provider ? (
              <Tag tone="green">{job.new_provider} takes it</Tag>
            ) : (
              <Tag tone="amber">Customer chooses a new time</Tag>
            )}
          </li>
        ))}
      </ul>
      {asked > 0 && (
        <p className="note">
          Nobody else is free for {asked === 1 ? "one job" : `${asked} jobs`}. The customer gets an
          email and chooses a new time on the booking page. You can also move the booking yourself.
        </p>
      )}
    </>
  );
}

export function resultOf(jobs: JobHandover[]): string {
  const given = jobs.filter((job) => job.new_provider).length;
  const asked = jobs.length - given;
  return [
    given > 0 && `${count(given, "job")} given to a colleague.`,
    asked > 0 && `${count(asked, "customer")} asked to choose a new time.`,
  ]
    .filter(Boolean)
    .join(" ");
}

/** Tries again: somebody may be free by now. `path` is the provider's address in the API. */
export function SolveJobs({ path }: { path: string }) {
  const solve = useSave(
    () => api<JobHandover[]>("POST", `${path}/solve-jobs`),
    (jobs) =>
      toast(
        jobs.some((job) => job.new_provider)
          ? resultOf(jobs)
          : "Nobody else is free at that time. The customer has an email to choose a new one.",
      ),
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
    </>
  );
}
