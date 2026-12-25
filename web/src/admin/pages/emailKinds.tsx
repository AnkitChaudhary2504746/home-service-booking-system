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
  booking_new_time_needed: {
    label: "New time needed",
    when: "Sent when the provider cannot come and nobody else is free at that time.",
  },
  booking_time_stays: {
    label: "Time stays",
    when: "Sent after \"New time needed\", if we can come as planned after all.",
  },
  booking_provider_changed: {
    label: "Somebody else comes",
    when: "Sent when another provider takes the job at the same time.",
  },
  access_code: {
    label: "Access code",
    when: "Sent when a customer opens one booking with its Booking ID.",
  },
  login_code: { label: "Login code", when: "Sent when a customer logs in or registers." },
};

/** Customers cannot do without these, so they have no off switch. */
export const ALWAYS_SENT: EmailKind[] = ["access_code", "login_code"];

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
