import { FlaskConical, Mail, RotateCcw } from "lucide-react";
import { useCan } from "../../api/access";
import { api } from "../../api/client";
import { useGet, useSave, useSettings } from "../../api/hooks";
import type { Email, EmailDelivery, EmailStatus, Page } from "../../api/types";
import { dayOf, friendlyDay, nowIn, timeLabel } from "../../lib/time";
import { Dialog } from "../../ui/Dialog";
import { ErrorNote } from "../../ui/Form";
import {
  Button,
  Choices,
  Empty,
  Loaded,
  PAGE_SIZE,
  PageHeader,
  Pager,
  SearchBox,
  Tag,
} from "../../ui/parts";
import { toast } from "../../ui/Toasts";
import { useFilters, usePanel } from "../panels";
import { EMAIL_KINDS, EmailTabs } from "./emailKinds";

function EmailTag({ email, isLocal }: { email: Email; isLocal: boolean }) {
  const { status, attempts } = email;
  if (status === "failed") return <Tag tone="red">Failed</Tag>;
  if (status === "queued") {
    return <Tag tone="amber">{attempts > 0 ? "Trying again" : "Waiting"}</Tag>;
  }
  return isLocal ? <Tag tone="blue">Test inbox</Tag> : <Tag tone="green">Sent</Tag>;
}

export function EmailsPage() {
  const today = dayOf(nowIn(useSettings().timezone));
  const { get, setFilters, page, setPage } = useFilters();
  const [openId, setOpenId] = usePanel("email");
  const delivery = useGet<EmailDelivery>("/admin/email-delivery");
  const isLocal = delivery.data?.mode === "local";
  const status = get("status") as EmailStatus | "";
  const emails = useGet<Page<Email>>(
    "/admin/emails",
    { status, recipient: get("search"), limit: PAGE_SIZE, offset: page * PAGE_SIZE },
    { keepPrevious: true, refetchInterval: 10_000 },
  );
  const open = emails.data?.items.find((email) => String(email.id) === openId);

  return (
    <>
      <title>Emails | Admin</title>
      <PageHeader title="Emails" />
      <EmailTabs />
      {isLocal && (
        <p className="note note-icon">
          <FlaskConical aria-hidden />
          <span>
            <strong>Test mode: customers do not get these emails.</strong> They stay here, so you
            can read them. To send real emails, add your mail details to the server's .env file.
          </span>
        </p>
      )}
      <div className="filters">
        <SearchBox
          label="Email address"
          value={get("search")}
          onChange={(search) => setFilters({ search })}
        />
        <Choices<EmailStatus | "">
          label="Status"
          options={[
            { value: "", label: "All" },
            { value: "queued", label: "Waiting" },
            { value: "failed", label: "Failed" },
            { value: "sent", label: isLocal ? "Test inbox" : "Sent" },
          ]}
          value={status}
          onChange={(value) => setFilters({ status: value })}
        />
      </div>
      <Loaded query={emails} rows={6}>
        {({ items, total }) =>
          items.length === 0 ? (
            <Empty icon={<Mail aria-hidden />} title="No emails here">
              {status || get("search")
                ? "Try another status or address."
                : "The first one appears with the first booking."}
            </Empty>
          ) : (
            <>
              <table className="table table-links">
                <thead>
                  <tr>
                    <th>Subject</th>
                    <th>To</th>
                    <th>Written</th>
                    <th>Status</th>
                  </tr>
                </thead>
                <tbody>
                  {items.map((email) => (
                    <tr key={email.id} onClick={() => setOpenId(String(email.id))}>
                      <td>
                        <button
                          type="button"
                          className="row-button"
                          onClick={(event) => {
                            event.stopPropagation();
                            setOpenId(String(email.id));
                          }}
                        >
                          {email.subject}
                        </button>
                        <small>{EMAIL_KINDS[email.kind].label}</small>
                      </td>
                      <td className="break">{email.recipient}</td>
                      <td>
                        {friendlyDay(dayOf(email.created_at), today)}, {timeLabel(email.created_at)}
                      </td>
                      <td>
                        <EmailTag email={email} isLocal={isLocal} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <Pager total={total} page={page} onChange={setPage} />
            </>
          )
        }
      </Loaded>
      {open && (
        <EmailPanel email={open} isLocal={isLocal} today={today} onClose={() => setOpenId(null)} />
      )}
    </>
  );
}

function EmailPanel({
  email,
  isLocal,
  today,
  onClose,
}: {
  email: Email;
  isLocal: boolean;
  today: string;
  onClose: () => void;
}) {
  const [, openBooking] = usePanel("booking");
  const can = useCan();
  const retry = useSave(
    () => api<Email>("POST", `/admin/emails/${email.id}/retry`),
    () => toast("The email is waiting to be sent again."),
  );
  const at = (moment: string) => `${friendlyDay(dayOf(moment), today)}, ${timeLabel(moment)}`;
  return (
    <Dialog
      title={email.subject}
      kind="panel"
      onClose={onClose}
      footer={
        <div className="panel-actions">
          {email.status === "failed" && can("emails", "manage") && (
            <Button
              look="main"
              icon={<RotateCcw aria-hidden />}
              busy={retry.isPending}
              onClick={() => retry.mutate(undefined)}
            >
              Send again
            </Button>
          )}
          {email.booking_reference && can("bookings") && (
            <Button onClick={() => openBooking(email.booking_reference, ["email"])}>
              Open booking
            </Button>
          )}
        </div>
      }
    >
      <dl className="details">
        <div>
          <dt>To</dt>
          <dd className="break">{email.recipient}</dd>
        </div>
        <div>
          <dt>Status</dt>
          <dd>
            <EmailTag email={email} isLocal={isLocal} />{" "}
            {email.status === "sent" && email.sent_at && at(email.sent_at)}
            {email.status === "queued" &&
              email.attempts > 0 &&
              `Next try: ${at(email.next_attempt_at)}`}
          </dd>
        </div>
      </dl>
      {email.last_error && (
        <p className="note note-error">
          <strong>What went wrong:</strong> {email.last_error}
        </p>
      )}
      <ErrorNote error={retry.error} />
      <div className="letter typed-text">{email.body}</div>
    </Dialog>
  );
}
