import { CalendarClock, CircleCheck, CirclePlay, CircleX, Mail, Phone, UserCog } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";
import { useCan } from "../../api/access";
import { api } from "../../api/client";
import { ApiError } from "../../api/errors";
import { useGet, useSave, useSettings } from "../../api/hooks";
import type {
  AvailableProvider,
  BookingDetail,
  BookingEvent,
  BookingStatus,
  Page,
  Provider,
} from "../../api/types";
import { money } from "../../lib/format";
import { clockOf, dayOf, friendlyDay, fullDay, longDay, nowIn, timeLabel } from "../../lib/time";
import { Dialog } from "../../ui/Dialog";
import { ErrorNote, Field, Form } from "../../ui/Form";
import { Button, Empty, Loaded, Tag } from "../../ui/parts";
import { toast } from "../../ui/Toasts";
import { SlotPicker } from "./SlotPicker";
import { isOpen, STATUS, StatusTag } from "./status";

type Props = { reference: string; onClose: () => void };
type Task = "move" | "assign" | "complete" | "cancel";

/** Everything about one booking, drawn as the job ticket. */
export function BookingPanel({ reference, onClose }: Props) {
  const path = `/admin/bookings/${encodeURIComponent(reference)}`;
  const query = useGet<BookingDetail>(path);
  const canChange = useCan()("bookings", "manage");
  const [task, setTask] = useState<Task | null>(null);
  const setStatus = useSave(
    (status: BookingStatus) => api<BookingDetail>("POST", `${path}/status`, { body: { status } }),
    (booking) => toast(`${booking.reference} is now ${STATUS[booking.status].label.toLowerCase()}.`),
  );

  const booking = query.data;
  if (!booking) {
    const missing =
      query.error instanceof ApiError && (query.error.status === 404 || query.error.status === 422);
    return (
      <Dialog title={reference} kind="panel" onClose={onClose}>
        {missing ? (
          <Empty title="Booking not found">There is no booking with the ID {reference}.</Empty>
        ) : (
          <Loaded query={query}>{() => null}</Loaded>
        )}
      </Dialog>
    );
  }

  const close = () => setTask(null);
  return (
    <Dialog
      title={reference}
      kind="panel"
      onClose={onClose}
      header={<TicketHead booking={booking} />}
      footer={
        canChange && (
          <Actions
            booking={booking}
            busy={setStatus.isPending}
            onStatus={setStatus.mutate}
            onTask={setTask}
          />
        )
      }
    >
      <ErrorNote error={setStatus.error} />
      {booking.needs_new_time && <ProviderAway booking={booking} />}
      <Details booking={booking} />
      <History events={booking.history} />
      {task === "move" && <Move booking={booking} path={path} onClose={close} />}
      {task === "assign" && <Assign booking={booking} path={path} onClose={close} />}
      {(task === "complete" || task === "cancel") && (
        <Finish booking={booking} path={path} status={task} onClose={close} />
      )}
    </Dialog>
  );
}

function ProviderAway({ booking }: { booking: BookingDetail }) {
  return (
    <p className="note">
      <strong>{booking.provider.name} cannot come at this time.</strong>{" "}
      {booking.customer_asked
        ? "Nobody else was free, so the customer got an email to choose a new time. You can also move it for them, or change the provider."
        : "The customer does not know it yet. Change the provider, move the booking, or call them."}
    </p>
  );
}

function TicketHead({ booking }: { booking: BookingDetail }) {
  return (
    <div className="ticket-head">
      <p className="ticket-id">{booking.reference}</p>
      <h2>{booking.service.name}</h2>
      <p>
        {longDay(dayOf(booking.starts_at))}, {timeLabel(booking.starts_at)} to{" "}
        {timeLabel(booking.ends_at)}
      </p>
      <StatusTag status={booking.status} />
    </div>
  );
}

function Actions({
  booking: { status, starts_at },
  busy,
  onStatus,
  onTask,
}: {
  booking: BookingDetail;
  busy: boolean;
  onStatus: (status: BookingStatus) => void;
  onTask: (task: Task) => void;
}) {
  const today = dayOf(nowIn(useSettings().timezone));
  if (status === "completed" || status === "cancelled") {
    return <p className="panel-done">This booking is {status}, so it cannot be changed.</p>;
  }
  // Before the day of the visit, starting it is almost always a slip, so it moves to the list.
  const canStart = dayOf(starts_at) <= today;
  const early: BookingStatus[] = canStart ? [] : ["in_progress"];
  const others: Partial<Record<BookingStatus, BookingStatus[]>> = {
    pending: [],
    confirmed: ["pending", ...early],
    assigned: ["pending", "confirmed", ...early],
    in_progress: ["confirmed"],
  };
  return (
    <div className="panel-actions">
      {status === "pending" && (
        <Button
          look="main"
          busy={busy}
          icon={<CircleCheck aria-hidden />}
          onClick={() => onStatus("confirmed")}
        >
          Confirm booking
        </Button>
      )}
      {canStart && (status === "confirmed" || status === "assigned") && (
        <Button
          look="main"
          busy={busy}
          icon={<CirclePlay aria-hidden />}
          onClick={() => onStatus("in_progress")}
        >
          Start job
        </Button>
      )}
      {status === "in_progress" && (
        <Button
          look="main"
          icon={<CircleCheck aria-hidden />}
          disabled={busy}
          onClick={() => onTask("complete")}
        >
          Complete job
        </Button>
      )}
      {isOpen(status) && (
        <>
          <Button icon={<CalendarClock aria-hidden />} onClick={() => onTask("move")}>
            Move
          </Button>
          <Button icon={<UserCog aria-hidden />} onClick={() => onTask("assign")}>
            Change provider
          </Button>
          <Button look="danger" icon={<CircleX aria-hidden />} onClick={() => onTask("cancel")}>
            Cancel booking
          </Button>
        </>
      )}
      {others[status]?.length ? (
        <label className="other-status">
          <span className="visually-hidden">Set another status</span>
          <select
            value=""
            disabled={busy}
            onChange={(event) => onStatus(event.target.value as BookingStatus)}
          >
            <option value="" disabled>
              Other status
            </option>
            {others[status]?.map((next) => (
              <option key={next} value={next}>
                {status === "in_progress" ? "Not started yet (back to confirmed)" : STATUS[next].label}
              </option>
            ))}
          </select>
        </label>
      ) : null}
    </div>
  );
}

function Details({ booking }: { booking: BookingDetail }) {
  const { currency } = useSettings();
  const can = useCan();
  return (
    <dl className="details">
      <div>
        <dt>Customer</dt>
        <dd>
          {can("customers") ? (
            <Link to={`/customers?customer=${booking.customer.id}`}>{booking.contact_name}</Link>
          ) : (
            booking.contact_name
          )}
          <span className="contact-links">
            <a href={`tel:${booking.contact_mobile_number}`}>
              <Phone aria-hidden />
              {booking.contact_mobile_number}
            </a>
            <a href={`mailto:${booking.customer.email}`}>
              <Mail aria-hidden />
              {booking.customer.email}
            </a>
          </span>
        </dd>
      </div>
      <div>
        <dt>Address</dt>
        <dd className="typed-text">{booking.address}</dd>
      </div>
      <div>
        <dt>Problem</dt>
        <dd className="typed-text">{booking.issue_description}</dd>
      </div>
      <div className="details-pair">
        <div>
          <dt>Provider</dt>
          <dd>
            {can("providers") ? (
              <Link to={`/providers/${booking.provider.id}`}>{booking.provider.name}</Link>
            ) : (
              booking.provider.name
            )}
          </dd>
        </div>
        <div>
          <dt>Price</dt>
          <dd className="price">{money(booking.price, currency)}</dd>
        </div>
      </div>
    </dl>
  );
}

function describeEvent(event: BookingEvent): string {
  const when = `${fullDay(dayOf(event.starts_at))}, ${timeLabel(event.starts_at)}`;
  switch (event.action) {
    case "created":
      return `Booked for ${when}. ${event.provider.name} was chosen.`;
    case "rescheduled":
      return `Moved to ${when} with ${event.provider.name}.`;
    case "provider_changed":
      return `Given to ${event.provider.name}.`;
    case "new_time_requested":
      return "Nobody else was free. The customer was asked to choose a new time.";
    case "new_time_not_needed":
      return "We can come as planned. The customer was told that the time stays.";
    case "status_changed":
      return `Status set to ${STATUS[event.status].label.toLowerCase()}.`;
  }
}

function History({ events }: { events: BookingEvent[] }) {
  const today = dayOf(nowIn(useSettings().timezone));
  return (
    <section className="history">
      <h3>History</h3>
      <ol>
        {events.toReversed().map((event) => (
          <li key={event.created_at + event.action} className={`dot-${STATUS[event.status].tone}`}>
            <p>{describeEvent(event)}</p>
            {event.note && <p className="history-note typed-text">{event.note}</p>}
            <time dateTime={event.created_at}>
              {friendlyDay(dayOf(event.created_at), today)}, {timeLabel(event.created_at)}
            </time>
          </li>
        ))}
      </ol>
    </section>
  );
}

type TaskProps = { booking: BookingDetail; path: string; onClose: () => void };

function NoteField({ value, onChange }: { value: string; onChange: (value: string) => void }) {
  return (
    <Field label="Note for your team" optional hint="Customers never see this.">
      {(props) => (
        <input
          {...props}
          type="text"
          maxLength={500}
          value={value}
          onChange={(event) => onChange(event.target.value)}
        />
      )}
    </Field>
  );
}

function Move({ booking, path, onClose }: TaskProps) {
  const [startsAt, setStartsAt] = useState("");
  const [note, setNote] = useState("");
  const move = useSave(
    () =>
      api<BookingDetail>("POST", `${path}/reschedule`, { body: { starts_at: startsAt, note } }),
    (moved) => {
      toast(
        moved.provider.id === booking.provider.id
          ? "Booking moved."
          : `Booking moved. ${moved.provider.name} does the job now.`,
      );
      onClose();
    },
  );
  const suggestions = move.error instanceof ApiError ? move.error.suggestedTimes : [];

  return (
    <Dialog
      title="Move booking"
      size="large"
      onClose={onClose}
      footer={
        <>
          <Button onClick={onClose}>Go back</Button>
          <Button look="main" type="submit" form="move" busy={move.isPending} disabled={!startsAt}>
            Move booking
          </Button>
        </>
      }
    >
      <Form id="move" onSubmit={() => startsAt && move.mutate(undefined)} error={move.error}>
        <p>
          Now: {longDay(dayOf(booking.starts_at))}, {timeLabel(booking.starts_at)} with{" "}
          {booking.provider.name}. If they are busy at the new time, someone else gets the job. The
          customer gets an email.
        </p>
        <SlotPicker
          path={path}
          value={startsAt}
          onChange={setStartsAt}
          suggestions={suggestions}
          allowTyping
        />
        <NoteField value={note} onChange={setNote} />
      </Form>
    </Dialog>
  );
}

function Assign({ booking, path, onClose }: TaskProps) {
  const [chosen, setChosen] = useState<number | null>(null);
  const [note, setNote] = useState("");
  const free = useGet<AvailableProvider[]>(
    `/admin/services/${booking.service.id}/available-providers`,
    { starts_at: `${dayOf(booking.starts_at)}T${clockOf(booking.starts_at)}` },
  );
  // Everybody who does this service. Roles without access to providers see only who is free.
  const canSeeProviders = useCan()("providers");
  const able = useGet<Page<Provider>>(
    "/admin/providers",
    { service_id: booking.service.id, is_active: true, limit: 100 },
    { enabled: canSeeProviders },
  );
  const choices = canSeeProviders ? { ...able, data: able.data?.items } : free;
  const assign = useSave(
    () =>
      api<BookingDetail>("POST", `${path}/assign`, { body: { provider_id: chosen, note } }),
    (changed) => {
      toast(`${changed.provider.name} does the job now.`);
      onClose();
    },
  );
  const isFree = (id: number) => free.data?.some((provider) => provider.id === id) ?? false;

  return (
    <Dialog
      title="Change provider"
      onClose={onClose}
      footer={
        <>
          <Button onClick={onClose}>Go back</Button>
          <Button
            look="main"
            type="submit"
            form="assign"
            busy={assign.isPending}
            disabled={!chosen}
          >
            Change provider
          </Button>
        </>
      }
    >
      <Form id="assign" onSubmit={() => chosen && assign.mutate(undefined)} error={assign.error}>
        <p>
          {longDay(dayOf(booking.starts_at))}, {timeLabel(booking.starts_at)}. Now with{" "}
          {booking.provider.name}.
        </p>
        <Loaded<AvailableProvider[]> query={choices}>
          {(providers) => {
            const others = providers
              .filter((provider) => provider.id !== booking.provider.id)
              .sort((a, b) => Number(isFree(b.id)) - Number(isFree(a.id)));
            if (others.length === 0) {
              return (
                <Empty
                  title={
                    canSeeProviders ? "Nobody else does this service" : "Nobody else is free then"
                  }
                >
                  {canSeeProviders
                    ? `Add ${booking.service.name} to another provider first.`
                    : "Move the booking to another time instead."}
                </Empty>
              );
            }
            return (
              <fieldset className="options">
                <legend className="visually-hidden">Provider</legend>
                {others.map((provider) => (
                  <label key={provider.id} className="option">
                    <input
                      type="radio"
                      name="provider"
                      checked={chosen === provider.id}
                      onChange={() => setChosen(provider.id)}
                    />
                    <span>{provider.name}</span>
                    {free.data &&
                      (isFree(provider.id) ? <Tag tone="green">Free</Tag> : <Tag>Not free</Tag>)}
                  </label>
                ))}
              </fieldset>
            );
          }}
        </Loaded>
        <NoteField value={note} onChange={setNote} />
      </Form>
    </Dialog>
  );
}

function Finish({
  booking,
  path,
  status,
  onClose,
}: TaskProps & { status: "complete" | "cancel" }) {
  const [note, setNote] = useState("");
  const cancelling = status === "cancel";
  const finish = useSave(
    () =>
      api<BookingDetail>("POST", `${path}/status`, {
        body: { status: cancelling ? "cancelled" : "completed", note },
      }),
    () => {
      toast(cancelling ? "Booking cancelled." : "Job completed.");
      onClose();
    },
  );
  const title = cancelling ? "Cancel this booking?" : "Complete this job?";
  return (
    <Dialog
      title={title}
      size="small"
      onClose={onClose}
      footer={
        <>
          <Button onClick={onClose}>Go back</Button>
          <Button
            look={cancelling ? "danger" : "main"}
            type="submit"
            form="finish"
            busy={finish.isPending}
          >
            {cancelling ? "Cancel booking" : "Complete job"}
          </Button>
        </>
      }
    >
      <Form id="finish" onSubmit={() => finish.mutate(undefined)} error={finish.error}>
        <p>
          {booking.service.name} for {booking.contact_name}. The customer gets an email. This cannot
          be undone.
        </p>
        <NoteField value={note} onChange={setNote} />
      </Form>
    </Dialog>
  );
}
