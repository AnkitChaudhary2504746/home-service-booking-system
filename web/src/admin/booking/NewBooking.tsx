import { useState } from "react";
import { useCan } from "../../api/access";
import { api } from "../../api/client";
import { ApiError } from "../../api/errors";
import { useGet, useSave, useSettings } from "../../api/hooks";
import type { BookingConfirmation, Customer, Page, ServicePublic } from "../../api/types";
import { money } from "../../lib/format";
import { durationLabel } from "../../lib/time";
import { Dialog } from "../../ui/Dialog";
import { Field, fieldError, Form } from "../../ui/Form";
import { Button, Empty, Loaded, SearchBox } from "../../ui/parts";
import { toast } from "../../ui/Toasts";
import { SlotPicker } from "./SlotPicker";

type Props = { onClose: () => void; onCreated: (reference: string) => void };

const EMPTY = { name: "", mobile_number: "", email: "", address: "", issue_description: "" };

/** Takes a booking for someone on the phone, in the order in which they talk about it. */
export function NewBooking({ onClose, onCreated }: Props) {
  const { currency } = useSettings();
  const [serviceId, setServiceId] = useState<number | null>(null);
  const [startsAt, setStartsAt] = useState("");
  const [form, setForm] = useState(EMPTY);
  const canSeeCustomers = useCan()("customers");
  // The same list that customers see, so nothing here can turn out to be hidden from them.
  const services = useGet<Page<ServicePublic>>("/services", { limit: 100 });
  const create = useSave(
    () =>
      api<BookingConfirmation>("POST", "/admin/bookings", {
        body: { ...form, service_id: serviceId, starts_at: startsAt || null },
      }),
    ({ reference }) => {
      toast(`${reference} is booked.`);
      onCreated(reference);
    },
  );
  const suggestions = create.error instanceof ApiError ? create.error.suggestedTimes : [];
  const error = (name: string) => fieldError(create.error, name);
  const set = (name: keyof typeof EMPTY) => (event: { target: { value: string } }) =>
    setForm({ ...form, [name]: event.target.value });

  return (
    <Dialog
      title="New booking"
      size="large"
      onClose={onClose}
      footer={
        <>
          <Button onClick={onClose}>Close without booking</Button>
          <Button
            look="main"
            type="submit"
            form="new-booking"
            busy={create.isPending}
            disabled={!serviceId || !startsAt}
          >
            Book this visit
          </Button>
        </>
      }
    >
      <Form
        id="new-booking"
        className="form form-steps"
        onSubmit={() => serviceId && startsAt && create.mutate(undefined)}
        error={create.error}
      >
        <section>
          <h3>What do they need?</h3>
          <Loaded query={services} rows={2}>
            {({ items }) =>
              items.length > 0 ? (
                <div className="service-options">
                  {items.map((service) => (
                    <button
                      key={service.id}
                      type="button"
                      aria-pressed={service.id === serviceId}
                      onClick={() => {
                        if (service.id !== serviceId) setStartsAt("");
                        setServiceId(service.id);
                      }}
                    >
                      <strong>{service.name}</strong>
                      <span>
                        {money(service.price, currency)}, {durationLabel(service.duration_minutes)}
                      </span>
                    </button>
                  ))}
                </div>
              ) : (
                <Empty title="No active services">Add a service first.</Empty>
              )
            }
          </Loaded>
        </section>

        <section>
          <h3>When?</h3>
          {serviceId ? (
            <SlotPicker
              key={serviceId}
              path={`/services/${serviceId}`}
              value={startsAt}
              onChange={setStartsAt}
              suggestions={suggestions}
            />
          ) : (
            <p className="muted">Choose a service to see the free times.</p>
          )}
        </section>

        <section>
          <h3>Who, and where?</h3>
          {canSeeCustomers && (
            <KnownCustomer
              onPick={({ name, email, mobile_number, address }) =>
                setForm({ ...form, name, email, mobile_number, address })
              }
            />
          )}
          <div className="form-grid">
            <Field label="Full name" error={error("name")}>
              {(props) => (
                <input {...props} type="text" value={form.name} onChange={set("name")} />
              )}
            </Field>
            <Field label="Mobile number" error={error("mobile_number")}>
              {(props) => (
                <input
                  {...props}
                  type="tel"
                  value={form.mobile_number}
                  onChange={set("mobile_number")}
                />
              )}
            </Field>
            <Field
              label="Email"
              error={error("email")}
              hint="The Booking ID is sent here."
              wide
            >
              {(props) => (
                <input {...props} type="email" value={form.email} onChange={set("email")} />
              )}
            </Field>
            <Field label="Address" error={error("address")} wide>
              {(props) => (
                <input {...props} type="text" value={form.address} onChange={set("address")} />
              )}
            </Field>
            <Field label="What is the problem?" error={error("issue_description")} wide>
              {(props) => (
                <textarea
                  {...props}
                  rows={3}
                  maxLength={2000}
                  value={form.issue_description}
                  onChange={set("issue_description")}
                />
              )}
            </Field>
          </div>
        </section>
      </Form>
    </Dialog>
  );
}

function KnownCustomer({ onPick }: { onPick: (customer: Customer) => void }) {
  const [search, setSearch] = useState("");
  const found = useGet<Page<Customer>>(
    "/admin/customers",
    { search, limit: 5 },
    { enabled: search.trim().length >= 2 },
  );
  return (
    <div className="known-customer">
      <SearchBox label="Booked before? Find them by name or number" value={search} onChange={setSearch} />
      {search.trim().length >= 2 && found.data && (
        <ul aria-label="Known customers">
          {found.data.items.map((customer) => (
            <li key={customer.id}>
              <button
                type="button"
                onClick={() => {
                  onPick(customer);
                  setSearch("");
                }}
              >
                <strong>{customer.name}</strong> {customer.mobile_number}
              </button>
            </li>
          ))}
          {found.data.items.length === 0 && (
            <li className="muted">Nobody found. Fill in the details below.</li>
          )}
        </ul>
      )}
    </div>
  );
}
