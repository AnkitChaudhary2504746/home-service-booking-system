import { ArrowRight, ChevronLeft, ChevronRight, CircleCheck, Plus } from "lucide-react";
import { type ReactNode, useEffect, useState } from "react";
import { Link } from "react-router";
import { useCan } from "../../api/access";
import { useGet, useSettings } from "../../api/hooks";
import type { Booking, Email, Page, Provider, ProviderDay, Service } from "../../api/types";
import { count } from "../../lib/format";
import { addDays, dayOf, friendlyDay, longDay, minutesOf, nowIn } from "../../lib/time";
import { Button, Empty, Loaded, PageHeader } from "../../ui/parts";
import { isOpen } from "../booking/status";
import { useFilters, usePanel } from "../panels";
import { DayPlanner } from "./DayPlanner";

const LIVE = { refetchInterval: 30_000 };

function useNow(): string {
  const { timezone } = useSettings();
  const [now, setNow] = useState(() => nowIn(timezone));
  useEffect(() => {
    setNow(nowIn(timezone));
    const timer = setInterval(() => setNow(nowIn(timezone)), 15_000);
    return () => clearInterval(timer);
  }, [timezone]);
  return now;
}

export function TodayPage() {
  const now = useNow();
  const today = dayOf(now);
  const { get, setFilters } = useFilters();
  const asked = get("day");
  const day = /^20\d\d-\d\d-\d\d$/.test(asked) && !Number.isNaN(Date.parse(asked)) ? asked : today;
  const show = (next: string) => setFilters({ day: next === today ? null : next });
  const [, openBooking] = usePanel("booking");
  const [, setCreating] = usePanel("new");

  const can = useCan();
  const canSeeProviders = can("providers");
  const loadedPlans = useGet<ProviderDay[]>("/admin/provider-days", { date: day }, {
    ...LIVE,
    keepPrevious: true,
    enabled: canSeeProviders,
  });
  const bookings = useGet<Page<Booking>>(
    "/admin/bookings",
    { date_from: day, date_to: day, limit: 100 },
    LIVE,
  );
  // Without access to providers, the planner shows only the jobs and not who is working.
  const plansOfDay = canSeeProviders
    ? loadedPlans
    : { ...bookings, data: bookings.data && ([] as ProviderDay[]) };
  const jobs = bookings.data?.items.filter((booking) => booking.status !== "cancelled") ?? [];
  const cancelled = (bookings.data?.items.length ?? 0) - jobs.length;
  const isNear = [-1, 0, 1].some((offset) => addDays(today, offset) === day);
  const hidden = (bookings.data?.total ?? 0) - (bookings.data?.items.length ?? 0);

  return (
    <>
      <title>Today | Admin</title>
      <PageHeader
        title={isNear ? `${friendlyDay(day, today)}, ${longDay(day)}` : longDay(day)}
        intro={bookings.data ? summary(jobs, cancelled) : "Loading the day"}
      >
        <div className="day-steps">
          <button type="button" className="icon-button" onClick={() => show(addDays(day, -1))}>
            <ChevronLeft aria-hidden />
            <span className="visually-hidden">Day before</span>
          </button>
          <Button disabled={day === today} onClick={() => show(today)}>
            Today
          </Button>
          <button type="button" className="icon-button" onClick={() => show(addDays(day, 1))}>
            <ChevronRight aria-hidden />
            <span className="visually-hidden">Day after</span>
          </button>
          <input
            type="date"
            aria-label="Choose a day"
            min="2000-01-01"
            max="2099-12-31"
            value={day}
            onChange={(event) => event.target.value >= "2000" && show(event.target.value)}
          />
        </div>
        {can("bookings", "manage") && (
          <Button look="main" icon={<Plus aria-hidden />} onClick={() => setCreating("1")}>
            New booking
          </Button>
        )}
      </PageHeader>

      <Loaded query={plansOfDay}>
        {(plans) =>
          plans.length === 0 && jobs.length === 0 && !canSeeProviders ? (
            <Empty title="No jobs on this day">New bookings appear here by themselves.</Empty>
          ) : plans.length === 0 && jobs.length === 0 ? (
            <Empty
              title="Add the people who do the jobs"
              action={
                <Link className="button button-main" to="/providers">
                  Go to providers
                </Link>
              }
            >
              Their day appears here, with every job in its place.
            </Empty>
          ) : (
            <DayPlanner
              day={day}
              now={day === today ? minutesOf(now.slice(11)) : null}
              providers={plans}
              bookings={jobs}
              onOpen={openBooking}
            />
          )
        }
      </Loaded>
      <p className="planner-key">
        {canSeeProviders && "White is working time, grey is not. "}The planner updates itself every
        30 seconds.
      </p>
      {hidden > 0 && (
        <p className="muted">
          The planner shows the first 100 bookings.{" "}
          <Link to={`/bookings?when=day&day=${day}`}>See all {bookings.data?.total}</Link>
        </p>
      )}
      <Attention today={today} now={now} />
    </>
  );
}

function summary(jobs: Booking[], cancelled: number): string {
  const number = (...statuses: Booking["status"][]) =>
    jobs.filter((job) => statuses.includes(job.status)).length;
  const parts = [
    [number("pending", "confirmed", "assigned"), "to start"],
    [number("in_progress"), "in progress"],
    [number("completed"), "done"],
    [cancelled, "cancelled"],
  ]
    .filter(([amount]) => amount)
    .map(([amount, label]) => `${amount} ${label}`);
  return jobs.length + cancelled === 0
    ? "No jobs on this day."
    : `${count(jobs.length, "job")}: ${parts.join(", ")}.`;
}

/** Things that go wrong silently unless somebody looks. Hidden when all is well. */
function Attention({ today, now }: { today: string; now: string }) {
  const before = { date_to: addDays(today, -1), limit: 1 };
  const bookings = (status: string, more = {}) =>
    ["/admin/bookings", { status, limit: 1, ...more }] as const;
  const pending = useGet<Page<Booking>>(...bookings("pending", { date_from: today }), LIVE);
  const away = useGet<Page<Booking>>("/admin/bookings", { needs_new_time: true, limit: 1 }, LIVE);
  const stalePending = useGet<Page<Booking>>(...bookings("pending", before), LIVE);
  const staleConfirmed = useGet<Page<Booking>>(...bookings("confirmed", before), LIVE);
  const staleAssigned = useGet<Page<Booking>>(...bookings("assigned", before), LIVE);
  const unfinished = useGet<Page<Booking>>(...bookings("in_progress", before), LIVE);
  const todays = useGet<Page<Booking>>(
    "/admin/bookings",
    { date_from: today, date_to: today, limit: 100 },
    LIVE,
  );
  const can = useCan();
  const withEmails = { enabled: can("emails") };
  const withProviders = { enabled: can("providers") };
  const withServices = { enabled: can("providers") && can("services") };
  const failed = useGet<Page<Email>>(
    "/admin/emails",
    { status: "failed", limit: 1 },
    { ...LIVE, ...withEmails },
  );
  const plans = useGet<ProviderDay[]>(
    "/admin/provider-days",
    { date: today },
    { ...LIVE, ...withProviders },
  );
  const active = { is_active: true, limit: 100 };
  const services = useGet<Page<Service>>("/admin/services", active, withServices);
  const providers = useGet<Page<Provider>>("/admin/providers", active, withServices);

  const queries = [
    away,
    pending,
    stalePending,
    staleConfirmed,
    staleAssigned,
    unfinished,
    todays,
    ...(withEmails.enabled ? [failed] : []),
    ...(withProviders.enabled ? [plans] : []),
    ...(withServices.enabled ? [services, providers] : []),
  ];
  const items: { key: string; to: string; text: ReactNode }[] = [];
  const add = (key: string, to: string, amount: number | undefined, text: string) => {
    if (amount) items.push({ key, to, text });
  };

  const unserved = away.data?.total;
  add(
    "new-time",
    "/bookings?when=all&status=new_time",
    unserved,
    `${count(unserved ?? 0, "booking")} ${unserved === 1 ? "needs" : "need"} a new time, because the provider cannot come`,
  );
  const waiting = pending.data?.total;
  add("pending", "/bookings?status=pending", waiting, `${count(waiting ?? 0, "booking")} waiting for you to confirm`);
  const late = todays.data?.items.filter(
    ({ status, starts_at }) => isOpen(status) && starts_at.slice(0, 16) < now,
  ).length;
  add(
    "late",
    `/bookings?when=day&day=${today}`,
    late,
    `${count(late ?? 0, "job")} today should have started already`,
  );
  const never = [
    { status: "pending", total: stalePending.data?.total },
    { status: "confirmed", total: staleConfirmed.data?.total },
    { status: "assigned", total: staleAssigned.data?.total },
  ];
  for (const { status, total } of never) {
    add(
      `never-${status}`,
      `/bookings?when=past&status=${status}`,
      total,
      `${count(total ?? 0, "job")} from earlier days never started (${status})`,
    );
  }
  const open = unfinished.data?.total;
  add(
    "unfinished",
    "/bookings?when=past&status=in_progress",
    open,
    `${count(open ?? 0, "job")} from earlier days not completed yet`,
  );
  const emails = failed.data?.total;
  add("emails", "/emails?status=failed", emails, `${count(emails ?? 0, "email")} could not be sent`);
  for (const plan of plans.data ?? []) {
    if (!plan.has_weekly_hours) {
      add(
        `hours-${plan.id}`,
        `/providers/${plan.id}`,
        1,
        `${plan.name} has no working hours, so nobody can book them`,
      );
    }
  }
  if (services.data && providers.data && providers.data.total <= providers.data.limit) {
    const covered = new Set(providers.data.items.flatMap((p) => p.services.map((s) => s.id)));
    for (const service of services.data.items) {
      if (!covered.has(service.id)) {
        add(
          `service-${service.id}`,
          "/providers",
          1,
          `No provider does ${service.name}, so customers cannot book it`,
        );
      }
    }
  }

  // Say "all is well" only when every answer is there and says so.
  const failedToLoad = queries.some((query) => query.isError);
  if (queries.some((query) => query.isPending) && items.length === 0) return null;
  return (
    <section className="attention">
      <h2>Needs attention</h2>
      {items.length > 0 ? (
        <ul>
          {items.map(({ key, to, text }) => (
            <li key={key}>
              <Link to={to}>
                {text}
                <ArrowRight aria-hidden />
              </Link>
            </li>
          ))}
        </ul>
      ) : (
        !failedToLoad && (
          <p className="all-good">
            <CircleCheck aria-hidden />
            Nothing. Everything is on track.
          </p>
        )
      )}
      {failedToLoad && <p className="note note-error">Some checks could not be loaded.</p>}
    </section>
  );
}
