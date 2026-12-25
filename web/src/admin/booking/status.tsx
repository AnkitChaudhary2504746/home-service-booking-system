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

export const STATUSES = Object.keys(STATUS) as BookingStatus[];

export function StatusTag({ status }: { status: BookingStatus }) {
  return <Tag tone={STATUS[status].tone}>{STATUS[status].label}</Tag>;
}

/** The job has not started, so it can still be moved, given to someone else or cancelled. */
export const isOpen = (status: BookingStatus) =>
  status === "pending" || status === "confirmed" || status === "assigned";
