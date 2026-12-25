import { useMutation } from "@tanstack/react-query";
import { ArrowLeft, Mail, Phone } from "lucide-react";
import { useState } from "react";
import { Link, useParams } from "react-router";
import { useCan } from "../../api/access";
import { api } from "../../api/client";
import { ApiError } from "../../api/errors";
import { useGet, useSave, useSettings } from "../../api/hooks";
import type { Booking, JobHandover, Page, Provider, WeeklySchedule } from "../../api/types";
import { dayOf, friendlyDay, nowIn, timeLabel } from "../../lib/time";
import { Confirm } from "../../ui/Confirm";
import { ActiveTag, Button, Loaded, PageHeader, Tag } from "../../ui/parts";
import { toast } from "../../ui/Toasts";
import { Handovers, resultOf, SolveJobs } from "../booking/handover";
import { isOpen, NewTimeTag, StatusTag } from "../booking/status";
import { usePanel } from "../panels";
import { NotFoundPage } from "./NotFoundPage";
import { ProviderForm } from "./ProviderForm";
import { TimeOffCard } from "./TimeOffCard";
import { WeeklyHours } from "./WeeklyHours";

export function ProviderPage() {
  const { id = "" } = useParams();
  return <ProviderScreen key={id} id={id} />;
}

function ProviderScreen({ id }: { id: string }) {
  const path = `/admin/providers/${encodeURIComponent(id)}`;
  const query = useGet<Provider>(path);
  const hours = useGet<WeeklySchedule>(`${path}/working-hours`);
  const can = useCan();
  const canChange = can("providers", "manage");
  const [editing, setEditing] = useState(false);
  const [deactivating, setDeactivating] = useState(false);
  // Asked as soon as the question is open, so that nobody deactivates without knowing.
  const jobs = useMutation({
    mutationFn: () =>
      api<JobHandover[]>("POST", `${path}/preview`, { body: { is_active: false } }),
  });
  const setActive = useSave(
    ({ is_active }: { is_active: boolean; jobs?: JobHandover[] }) =>
      api<Provider>("PATCH", path, { body: { is_active } }),
    (provider, { jobs: handedOver = [] }) => {
      setDeactivating(false);
      toast(
        provider.is_active
          ? `${provider.name} is active again.`
          : `${provider.name} is inactive now. ${resultOf(handedOver)}`.trim(),
      );
    },
  );

  if (query.error instanceof ApiError && [404, 422].includes(query.error.status)) {
    return <NotFoundPage />;
  }
  return (
    <>
      <Link className="back-link" to="/providers">
        <ArrowLeft aria-hidden />
        All providers
      </Link>
      <Loaded query={query}>
        {(provider) => (
          <>
            <title>{`${provider.name} | Admin`}</title>
            <PageHeader
              title={provider.name}
              intro={
                <span className="contact-links contact-row">
                  <ActiveTag active={provider.is_active} />
                  <a href={`tel:${provider.mobile_number}`}>
                    <Phone aria-hidden />
                    {provider.mobile_number}
                  </a>
                  <a href={`mailto:${provider.email}`}>
                    <Mail aria-hidden />
                    {provider.email}
                  </a>
                </span>
              }
            >
              {canChange && <Button onClick={() => setEditing(true)}>Edit details</Button>}
              {canChange &&
                (provider.is_active ? (
                  <Button look="danger" onClick={() => {
                      setDeactivating(true);
                      jobs.mutate();
                    }}>
                    Deactivate
                  </Button>
                ) : (
                  <Button
                    look="main"
                    busy={setActive.isPending}
                    onClick={() => setActive.mutate({ is_active: true })}
                  >
                    Activate
                  </Button>
                ))}
            </PageHeader>
            <div className="provider-grid">
              <div className="stack">
                <Loaded query={hours} rows={7}>
                  {(schedule) => (
                    <WeeklyHours
                      path={`${path}/working-hours`}
                      schedule={schedule}
                      readOnly={!canChange}
                    />
                  )}
                </Loaded>
              </div>
              <div className="stack">
                <section className="card">
                  <h2>Services and skills</h2>
                  {provider.services.length > 0 ? (
                    <ul className="tag-list">
                      {provider.services.map((service) => (
                        <li key={service.id}>
                          <Tag tone={service.is_active ? "teal" : "grey"}>
                            {service.name}
                            {!service.is_active && " (inactive)"}
                          </Tag>
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p className="note">
                      No services yet, so nobody can book {provider.name}.{" "}
                      {canChange && can("services") && (
                        <button
                          type="button"
                          className="text-button"
                          onClick={() => setEditing(true)}
                        >
                          Choose services
                        </button>
                      )}
                    </p>
                  )}
                  {provider.skills.length > 0 && (
                    <p className="muted">Skills: {provider.skills.join(", ")}</p>
                  )}
                </section>
                {can("bookings") && (
                  <NextJobs id={provider.id} path={path} canSolve={canChange && !provider.is_active} />
                )}
                <TimeOffCard path={path} name={provider.name} readOnly={!canChange} />
              </div>
            </div>
            {editing && (
              <ProviderForm
                provider={provider}
                onClose={() => setEditing(false)}
                onSaved={() => setEditing(false)}
              />
            )}
            {deactivating && (
              <Confirm
                title={`Deactivate ${provider.name}?`}
                confirm="Deactivate"
                busy={setActive.isPending || jobs.isPending}
                error={setActive.error ?? jobs.error}
                onConfirm={() => setActive.mutate({ is_active: false, jobs: jobs.data })}
                onClose={() => setDeactivating(false)}
              >
                <p>They get no new jobs. You can activate them again at any time.</p>
                {jobs.data && jobs.data.length > 0 && (
                  <>
                    <p>
                      <strong>This happens to their jobs:</strong>
                    </p>
                    <Handovers jobs={jobs.data} />
                  </>
                )}
              </Confirm>
            )}
          </>
        )}
      </Loaded>
    </>
  );
}

function NextJobs({ id, path, canSolve }: { id: number; path: string; canSolve: boolean }) {
  const today = dayOf(nowIn(useSettings().timezone));
  const [, openBooking] = usePanel("booking");
  const bookings = useGet<Page<Booking>>("/admin/bookings", {
    provider_id: id,
    date_from: today,
    limit: 50,
  });
  return (
    <section className="card">
      <div className="card-head">
        <h2>Next jobs</h2>
        <Link to={`/bookings?provider=${id}`}>See all</Link>
      </div>
      <Loaded query={bookings} rows={2}>
        {({ items }) => {
          const next = items
            .filter(({ status }) => isOpen(status) || status === "in_progress")
            .slice(0, 5);
          return next.length === 0 ? (
            <p className="muted">No jobs from today on.</p>
          ) : (
            <>
              <ul className="mini-list">
                {next.map((booking) => (
                  <li key={booking.reference}>
                    <button type="button" onClick={() => openBooking(booking.reference)}>
                      <span>
                        <strong>
                          {friendlyDay(dayOf(booking.starts_at), today)},{" "}
                          {timeLabel(booking.starts_at)}
                        </strong>
                        <small>
                          {booking.service.name} for {booking.contact_name}
                        </small>
                      </span>
                      {booking.needs_new_time ? (
                        <NewTimeTag />
                      ) : (
                        <StatusTag status={booking.status} />
                      )}
                    </button>
                  </li>
                ))}
              </ul>
              {canSolve && next.some((booking) => booking.needs_new_time) && (
                <div>
                  <SolveJobs path={path} />
                </div>
              )}
            </>
          );
        }}
      </Loaded>
    </section>
  );
}
