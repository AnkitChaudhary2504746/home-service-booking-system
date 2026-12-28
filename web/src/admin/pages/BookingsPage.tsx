import { ClipboardList, Plus } from "lucide-react";
import { useCan } from "../../api/access";
import { useGet, useSettings } from "../../api/hooks";
import type { Booking, Page, Provider, Service } from "../../api/types";
import { money } from "../../lib/format";
import { addDays, dayOf, friendlyDay, nowIn, timeLabel } from "../../lib/time";
import {
  Button,
  Choices,
  Empty,
  Loaded,
  PAGE_SIZE,
  PageHeader,
  Pager,
  SearchBox,
} from "../../ui/parts";
import { LateTag, NewTimeTag, STATUS, STATUSES, StatusTag } from "../booking/status";
import { useFilters, usePanel } from "../panels";

const TIMES = [
  { value: "", label: "From today" },
  { value: "past", label: "Past" },
  { value: "all", label: "All" },
  { value: "day", label: "One day" },
];

/** Not statuses of their own: open bookings whose provider cannot come, or that nobody started. */
const NEW_TIME = "new_time";
const LATE = "late";

export function BookingsPage() {
  const settings = useSettings();
  const can = useCan();
  const today = dayOf(nowIn(settings.timezone));
  const { get, setFilters, page, setPage } = useFilters();
  const [, openBooking] = usePanel("booking");
  const [, setCreating] = usePanel("new");

  const when = get("when");
  const day = get("day") || today;
  const range = {
    "": { date_from: today },
    past: { date_to: addDays(today, -1) },
    day: { date_from: day, date_to: day },
  }[when];
  const bookings = useGet<Page<Booking>>(
    "/admin/bookings",
    {
      ...range,
      newest_first: when === "past" || when === "all",
      search: get("search"),
      status: [NEW_TIME, LATE].includes(get("status")) ? null : get("status"),
      needs_new_time: get("status") === NEW_TIME ? true : null,
      is_late: get("status") === LATE ? true : null,
      provider_id: get("provider"),
      service_id: get("service"),
      limit: PAGE_SIZE,
      offset: page * PAGE_SIZE,
    },
    { keepPrevious: true, refetchInterval: 30_000 },
  );
  const providers = useGet<Page<Provider>>("/admin/providers", { limit: 100 }, {
    enabled: can("providers"),
  });
  const services = useGet<Page<Service>>("/admin/services", { limit: 100 }, {
    enabled: can("services"),
  });
  const filtered = ["search", "status", "provider", "service"].some((name) => get(name));

  return (
    <>
      <title>Bookings | Admin</title>
      <PageHeader title="Bookings">
        {can("bookings", "manage") && (
          <Button look="main" icon={<Plus aria-hidden />} onClick={() => setCreating("1")}>
            New booking
          </Button>
        )}
      </PageHeader>

      <div className="filters">
        <SearchBox
          label="Booking ID or name"
          value={get("search")}
          onChange={(search) => setFilters({ search })}
        />
        <Choices
          label="When"
          options={TIMES}
          value={when}
          onChange={(value) =>
            setFilters({ when: value || null, day: value === "day" ? day : null })
          }
        />
        {when === "day" && (
          <input
            type="date"
            aria-label="Day"
            min="2000-01-01"
            max="2099-12-31"
            value={day}
            onChange={(event) =>
              event.target.value >= "2000" && setFilters({ day: event.target.value })
            }
          />
        )}
        <select
          aria-label="Status"
          value={get("status")}
          onChange={(event) => setFilters({ status: event.target.value })}
        >
          <option value="">Any status</option>
          {STATUSES.map((status) => (
            <option key={status} value={status}>
              {STATUS[status].label}
            </option>
          ))}
          <option value={NEW_TIME}>Needs a new time</option>
          <option value={LATE}>Late to start</option>
        </select>
        {can("providers") && (
          <select
            aria-label="Provider"
            value={get("provider")}
            onChange={(event) => setFilters({ provider: event.target.value })}
          >
            <option value="">Any provider</option>
            {providers.data?.items.map(({ id, name }) => (
              <option key={id} value={id}>
                {name}
              </option>
            ))}
          </select>
        )}
        {can("services") && (
          <select
            aria-label="Service"
            value={get("service")}
            onChange={(event) => setFilters({ service: event.target.value })}
          >
            <option value="">Any service</option>
            {services.data?.items.map(({ id, name }) => (
              <option key={id} value={id}>
                {name}
              </option>
            ))}
          </select>
        )}
        {filtered && (
          <Button
            look="quiet"
            onClick={() =>
              setFilters({ search: null, status: null, provider: null, service: null })
            }
          >
            Clear filters
          </Button>
        )}
      </div>

      <Loaded query={bookings} rows={6}>
        {({ items, total }) =>
          items.length === 0 ? (
            <Empty
              icon={<ClipboardList aria-hidden />}
              title={filtered ? "No booking matches" : "No bookings here yet"}
            >
              {filtered
                ? "Try fewer filters, or look at all dates."
                : "New bookings appear by themselves, or add one for a customer on the phone."}
            </Empty>
          ) : (
            <>
              <table className="table table-links">
                <thead>
                  <tr>
                    <th>When</th>
                    <th>Customer</th>
                    <th>Service</th>
                    <th>Provider</th>
                    <th className="number">Price</th>
                    <th>Status</th>
                  </tr>
                </thead>
                <tbody>
                  {items.map((booking) => (
                    <tr key={booking.reference} onClick={() => openBooking(booking.reference)}>
                      <td>
                        <button
                          type="button"
                          className="row-button"
                          onClick={(event) => {
                            event.stopPropagation();
                            openBooking(booking.reference);
                          }}
                        >
                          {friendlyDay(dayOf(booking.starts_at), today)},{" "}
                          {timeLabel(booking.starts_at)}
                        </button>
                        <small>{booking.reference}</small>
                      </td>
                      <td>
                        {booking.contact_name}
                        <small>{booking.contact_mobile_number}</small>
                      </td>
                      <td>{booking.service.name}</td>
                      <td>{booking.provider.name}</td>
                      <td className="number">{money(booking.price, settings.currency)}</td>
                      <td>
                        <StatusTag status={booking.status} />
                        {booking.needs_new_time && <NewTimeTag />}
                        {booking.is_late && <LateTag />}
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
    </>
  );
}
