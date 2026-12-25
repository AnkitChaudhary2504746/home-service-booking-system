import { NavLink } from "react-router";
import type { EmailKind } from "../../api/types";

export const EMAIL_KINDS: Record<EmailKind, { label: string; when: string }> = {
  booking_created: { label: "Booking confirmed", when: "Sent after somebody books." },
  booking_rescheduled: { label: "Booking moved", when: "Sent when the time changes." },
  booking_cancelled: { label: "Booking cancelled", when: "Sent when a booking is cancelled." },
  booking_status_changed: {
    label: "Status changed",
    when: "Sent when a job starts, is completed, or gets another status.",
  },
  access_code: {
    label: "Access code",
    when: "Sent when a customer wants to see or change their booking.",
  },
};

export const KINDS = Object.keys(EMAIL_KINDS) as EmailKind[];

export function EmailTabs() {
  return (
    <nav className="tabs" aria-label="Emails">
      <NavLink to="/emails" end>
        Sent and waiting
      </NavLink>
      <NavLink to="/emails/wording">Wording</NavLink>
    </nav>
  );
}
