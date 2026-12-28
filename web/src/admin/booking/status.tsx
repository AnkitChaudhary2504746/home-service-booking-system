import type { BookingStatus } from "../../api/types";
import { Tag } from "../../ui/parts";

export const STATUS: Record<BookingStatus, { label: string; tone: string }> = {
  pending: { label: "Pending", tone: "amber" },
  confirmed: { label: "Confirmed", tone: "blue" },
  assigned: { label: "Assigned", tone: "teal" },
  in_progress: { label: "In progress", tone: "violet" },
  completed: { label: "Completed", tone: "green" },
  cancelled: { label: "Cancelled", tone: "grey" },
};

/** Without "assigned": every booking has a provider from the start, so nothing sets it any more. */
export const STATUSES = (Object.keys(STATUS) as BookingStatus[]).filter(
  (status) => status !== "assigned",
);

export function StatusTag({ status }: { status: BookingStatus }) {
  return <Tag tone={STATUS[status].tone}>{STATUS[status].label}</Tag>;
}

/** Shown next to the status when the provider cannot come at the time of the job. */
export const NewTimeTag = () => <Tag tone="red">Needs a new time</Tag>;

/** Shown next to the status when the job should have started already. */
export const LateTag = () => <Tag tone="red">Late to start</Tag>;

/** The job has not started, so it can still be moved, given to someone else or cancelled. */
export const isOpen = (status: BookingStatus) =>
  status === "pending" || status === "confirmed" || status === "assigned";
