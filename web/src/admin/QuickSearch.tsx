import { Plus } from "lucide-react";
import { type ReactNode, useEffect, useId, useState } from "react";
import { useNavigate } from "react-router";
import { useCan, useMe } from "../api/access";
import { useGet } from "../api/hooks";
import type { Booking, Customer, Page, Provider } from "../api/types";
import { dayOf, shortDay, timeLabel } from "../lib/time";
import { Dialog } from "../ui/Dialog";
import { StatusTag } from "./booking/status";
import { screensFor } from "./screens";

type Hit = { id: string; group: string; to: string; title: string; about?: ReactNode };

/** One place to find a booking, customer, provider or screen. Made for answering the phone. */
export function QuickSearch({ onClose }: { onClose: () => void }) {
  const [text, setText] = useState("");
  const [wanted, setWanted] = useState("");
  const [active, setActive] = useState(0);
  const navigate = useNavigate();
  const listId = useId();

  useEffect(() => {
    const timer = setTimeout(() => setWanted(text.trim()), 200);
    return () => clearTimeout(timer);
  }, [text]);

  const me = useMe();
  const can = useCan();
  const query = { search: wanted, limit: 5 };
  const options = { enabled: wanted.length >= 2, keepPrevious: true };
  const bookings = useGet<Page<Booking>>(
    "/admin/bookings",
    { ...query, newest_first: true },
    { ...options, enabled: options.enabled && can("bookings") },
  );
  const customers = useGet<Page<Customer>>("/admin/customers", query, {
    ...options,
    enabled: options.enabled && can("customers"),
  });
  const providers = useGet<Page<Provider>>("/admin/providers", query, {
    ...options,
    enabled: options.enabled && can("providers"),
  });

  const typed = text.trim().toLowerCase();
  const hits: Hit[] = [
    ...(options.enabled && typed.length >= 2
      ? [
          ...(bookings.data?.items ?? []).map((b) => ({
            id: `booking-${b.reference}`,
            group: "Bookings",
            to: `/bookings?booking=${b.reference}`,
            title: `${b.contact_name}, ${b.service.name}`,
            about: (
              <>
                {b.reference}, {shortDay(dayOf(b.starts_at))} {timeLabel(b.starts_at)}{" "}
                <StatusTag status={b.status} />
              </>
            ),
          })),
          ...(customers.data?.items ?? []).map((c) => ({
            id: `customer-${c.id}`,
            group: "Customers",
            to: `/customers?customer=${c.id}`,
            title: c.name,
            about: `${c.mobile_number}, ${c.email}`,
          })),
          ...(providers.data?.items ?? []).map((p) => ({
            id: `provider-${p.id}`,
            group: "Providers",
            to: `/providers/${p.id}`,
            title: p.name,
            about: p.mobile_number,
          })),
        ]
      : []),
    ...screensFor(me).filter((s) => s.label.toLowerCase().includes(typed)).map((s) => ({
      id: `screen-${s.label}`,
      group: "Go to",
      to: s.to,
      title: s.label,
    })),
  ];
  if (can("bookings", "manage") && "new booking".includes(typed)) {
    hits.push({ id: "new-booking", group: "Do", to: "?new=1", title: "New booking" });
  }
  const current = Math.min(active, hits.length - 1);
  const searching = typed !== wanted.toLowerCase() || bookings.isFetching || customers.isFetching;

  const open = (hit: Hit | undefined) => {
    if (!hit) return;
    onClose();
    void navigate(hit.to);
  };

  return (
    <Dialog
      title="Find anything"
      onClose={onClose}
      header={
        <input
          className="quick-input"
          type="text"
          role="combobox"
          autoFocus
          aria-label="Find a booking, customer or provider"
          aria-expanded
          aria-controls={listId}
          aria-activedescendant={hits[current] ? `${listId}-${hits[current].id}` : undefined}
          placeholder="Name, mobile number or Booking ID"
          maxLength={100}
          value={text}
          onChange={(event) => {
            setText(event.target.value);
            setActive(0);
          }}
          onKeyDown={(event) => {
            if (event.key === "ArrowDown") setActive(Math.min(current + 1, hits.length - 1));
            else if (event.key === "ArrowUp") setActive(Math.max(current - 1, 0));
            else if (event.key === "Enter") open(hits[current]);
            else return;
            event.preventDefault();
          }}
        />
      }
    >
      <ul className="quick-list" role="listbox" id={listId} aria-label="Results">
        {hits.map((hit, index) => (
          <li key={hit.id} role="presentation">
            {hit.group !== hits[index - 1]?.group && (
              <div className="quick-group" aria-hidden>
                {hit.group}
              </div>
            )}
            <div
              id={`${listId}-${hit.id}`}
              role="option"
              aria-selected={index === current}
              className="quick-hit"
              ref={(element) => {
                if (index === current) element?.scrollIntoView({ block: "nearest" });
              }}
              onMouseMove={() => index !== current && setActive(index)}
              onClick={() => open(hit)}
            >
              {hit.id === "new-booking" && <Plus aria-hidden />}
              <strong>{hit.title}</strong>
              {hit.about && <span>{hit.about}</span>}
            </div>
          </li>
        ))}
      </ul>
      {hits.length === 0 && (
        <p className="quick-none" role="status">
          {searching ? "Searching" : `Nothing found for "${text.trim()}".`}
        </p>
      )}
    </Dialog>
  );
}
