import { type CSSProperties, useEffect, useRef } from "react";
import { Link } from "react-router";
import { useCan } from "../../api/access";
import type { Booking, ProviderDay } from "../../api/types";
import { clockLabel, type Day, minutesOf, minutesOnDay, timeLabel } from "../../lib/time";
import { STATUS, StatusTag } from "../booking/status";

type Props = {
  day: Day;
  /** Minutes after midnight when `day` is today, otherwise null. */
  now: number | null;
  providers: ProviderDay[];
  bookings: Booking[];
  onOpen: (reference: string) => void;
};

type Row = { id: number; name: string; plan?: ProviderDay; bookings: Booking[] };

/** Rows are providers and the line from left to right is the day, so free time is visible. */
export function DayPlanner({ day, now, providers, bookings, onOpen }: Props) {
  const canSeeProviders = useCan()("providers");
  const rows = new Map<number, Row>(
    providers.map((plan) => [plan.id, { id: plan.id, name: plan.name, plan, bookings: [] }]),
  );
  for (const booking of bookings) {
    // An inactive provider can still have jobs from before.
    const row = rows.get(booking.provider.id) ?? { ...booking.provider, bookings: [] };
    row.bookings.push(booking);
    rows.set(row.id, row);
  }

  const span = (item: { starts_at: string; ends_at: string }) =>
    [minutesOnDay(item.starts_at, day), minutesOnDay(item.ends_at, day)] as const;
  const used = [...bookings, ...providers.flatMap((provider) => provider.working)].map(span);
  const from = Math.floor(Math.min(...used.map(([start]) => start), minutesOf("09:00")) / 60);
  const to = Math.ceil(Math.max(...used.map(([, end]) => end), minutesOf("18:00")) / 60);
  const hours = Array.from({ length: to - from }, (_, index) => from + index);
  const position = (minutes: number) => ((minutes / 60 - from) / (to - from)) * 100;
  const place = (item: { starts_at: string; ends_at: string }): CSSProperties => {
    const [start, end] = span(item).map((m) => Math.min(100, Math.max(0, position(m))));
    return { left: `${start}%`, width: `${(end ?? 0) - (start ?? 0)}%` };
  };
  const showNow = now !== null && now >= from * 60 && now <= to * 60;

  // On a small screen only a part of the day fits: begin at the current time or the first job.
  const scroller = useRef<HTMLDivElement>(null);
  const loaded = providers.length > 0;
  const focus = now ?? Math.min(...bookings.map((booking) => span(booking)[0]), minutesOf("09:00"));
  const start = position(Math.min(focus, to * 60) - 60) / 100;
  const startOnce = useRef(start);
  startOnce.current = start;
  useEffect(() => {
    const line = scroller.current?.querySelector(".planner-line");
    if (loaded && line && scroller.current) {
      scroller.current.scrollLeft = startOnce.current * line.clientWidth;
    }
  }, [day, loaded]);

  return (
    <div ref={scroller} className="planner" style={{ "--hours": hours.length } as CSSProperties}>
      <div className="planner-scroll">
        <div className="planner-hours" aria-hidden>
          {hours.map((hour) => (
            <span key={hour}>{clockLabel(`${hour}:00`).replace(":00", "")}</span>
          ))}
        </div>
        {[...rows.values()].map((row) => (
          <section key={row.id} className="planner-row" aria-label={row.name}>
            <h3>
              {canSeeProviders ? <Link to={`/providers/${row.id}`}>{row.name}</Link> : row.name}
              <small>{describe(row)}</small>
            </h3>
            <div className={canSeeProviders ? "planner-line" : "planner-line planner-line-plain"}>
              {row.plan?.working.map((period) => (
                <span
                  key={period.starts_at}
                  className="planner-working"
                  style={place(period)}
                  aria-hidden
                />
              ))}
              {row.plan?.time_off.map((item) => (
                <span key={item.id} className="planner-off" style={place(item)}>
                  <span>{item.reason || "Time off"}</span>
                </span>
              ))}
              {row.bookings.map((booking) => (
                <button
                  key={booking.reference}
                  type="button"
                  className={`planner-job tone-${STATUS[booking.status].tone}`}
                  style={place(booking)}
                  title={`${booking.service.name} for ${booking.contact_name}, ${timeLabel(booking.starts_at)} to ${timeLabel(booking.ends_at)}`}
                  onClick={() => onOpen(booking.reference)}
                >
                  <strong>{timeLabel(booking.starts_at).slice(0, -3)}</strong>
                  <span>{booking.service.name}</span>
                  <span>{booking.contact_name}</span>
                  <span className="planner-status">
                    <StatusTag status={booking.status} />
                  </span>
                </button>
              ))}
              {showNow && (
                <span className="planner-now" style={{ left: `${position(now)}%` }} aria-hidden />
              )}
            </div>
          </section>
        ))}
      </div>
    </div>
  );
}

function describe({ plan, bookings }: Row): string {
  if (bookings.length > 0) return bookings.length === 1 ? "1 job" : `${bookings.length} jobs`;
  if (!plan) return "Inactive";
  if (!plan.has_weekly_hours) return "No working hours yet";
  if (plan.working.length === 0) return "Day off";
  return plan.time_off.length > 0 ? "Time off" : "Free";
}
