import { Mail, Phone, Plus, Users } from "lucide-react";
import { useState } from "react";
import { useCan } from "../../api/access";
import { api } from "../../api/client";
import { useGet, useSave, useSettings } from "../../api/hooks";
import type { Booking, Customer, Page } from "../../api/types";
import { count } from "../../lib/format";
import { dayOf, friendlyDay, nowIn, timeLabel } from "../../lib/time";
import { Dialog } from "../../ui/Dialog";
import { email, fullMobile, mobile, onlyEmail, onlyName, personName, text } from "../../lib/checks";
import { Field, Form } from "../../ui/Form";
import { MobileInput } from "../../ui/MobileInput";
import {
  Avatar,
  Button,
  Empty,
  Loaded,
  PAGE_SIZE,
  PageHeader,
  Pager,
  SearchBox,
} from "../../ui/parts";
import { toast } from "../../ui/Toasts";
import { useChecks } from "../../ui/useChecks";
import { StatusTag } from "../booking/status";
import { useFilters, usePanel } from "../panels";

export function CustomersPage() {
  const { get, setFilters, page, setPage } = useFilters();
  const [open, setOpen] = usePanel("customer");
  const [adding, setAdding] = useState(false);
  const canChange = useCan()("customers", "manage");
  const search = get("search");
  const customers = useGet<Page<Customer>>(
    "/admin/customers",
    { search, limit: PAGE_SIZE, offset: page * PAGE_SIZE },
    { keepPrevious: true },
  );

  return (
    <>
      <title>Customers | Admin</title>
      <PageHeader title="Customers">
        {canChange && (
          <Button look="main" icon={<Plus aria-hidden />} onClick={() => setAdding(true)}>
            Add customer
          </Button>
        )}
      </PageHeader>
      <div className="filters">
        <SearchBox
          label="Name, email or mobile number"
          value={search}
          onChange={(value) => setFilters({ search: value })}
        />
      </div>
      <Loaded query={customers} rows={6}>
        {({ items, total }) =>
          items.length === 0 ? (
            <Empty
              icon={<Users aria-hidden />}
              title={search ? "Nobody matches" : "No customers yet"}
            >
              {search
                ? "Try a part of the name, email or number."
                : "Customers are added by themselves with their first booking."}
            </Empty>
          ) : (
            <>
              <table className="table table-links">
                <thead>
                  <tr>
                    <th>Name</th>
                    <th>Mobile number</th>
                    <th>Email</th>
                    <th>Address</th>
                  </tr>
                </thead>
                <tbody>
                  {items.map((customer) => (
                    <tr key={customer.id} onClick={() => setOpen(String(customer.id))}>
                      <td>
                        <span className="with-avatar">
                          <Avatar name={customer.name} />
                          <button
                            type="button"
                            className="row-button"
                            onClick={(event) => {
                              event.stopPropagation();
                              setOpen(String(customer.id));
                            }}
                          >
                            {customer.name}
                          </button>
                        </span>
                      </td>
                      <td>{customer.mobile_number}</td>
                      <td className="break">{customer.email}</td>
                      <td className="long-text">{customer.address}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <Pager total={total} page={page} onChange={setPage} />
            </>
          )
        }
      </Loaded>
      {open && <CustomerPanel key={open} id={open} onClose={() => setOpen(null)} />}
      {adding && (
        <CustomerForm
          onClose={() => setAdding(false)}
          onSaved={(customer) => {
            setAdding(false);
            setOpen(String(customer.id));
          }}
        />
      )}
    </>
  );
}

function CustomerPanel({ id, onClose }: { id: string; onClose: () => void }) {
  const today = dayOf(nowIn(useSettings().timezone));
  const [editing, setEditing] = useState(false);
  const [, openBooking] = usePanel("booking");
  const query = useGet<Customer>(`/admin/customers/${encodeURIComponent(id)}`);
  const can = useCan();
  const bookings = useGet<Page<Booking>>(
    "/admin/bookings",
    { customer_id: id, newest_first: true, limit: 50 },
    { enabled: can("bookings") },
  );
  const customer = query.data;

  return (
    <Dialog
      title={customer?.name ?? "Customer"}
      kind="panel"
      onClose={onClose}
      footer={
        customer &&
        can("customers", "manage") && (
          <Button onClick={() => setEditing(true)}>Edit details</Button>
        )
      }
    >
      <Loaded query={query}>
        {(data) => (
          <dl className="details">
            <div>
              <dt>Contact</dt>
              <dd className="contact-links">
                <a href={`tel:${data.mobile_number}`}>
                  <Phone aria-hidden />
                  {data.mobile_number}
                </a>
                <a href={`mailto:${data.email}`}>
                  <Mail aria-hidden />
                  {data.email}
                </a>
              </dd>
            </div>
            <div>
              <dt>Address</dt>
              <dd className="typed-text">{data.address}</dd>
            </div>
          </dl>
        )}
      </Loaded>
      {can("bookings") && (
        <section className="panel-section">
          <h3>Bookings</h3>
          <Loaded query={bookings} rows={2}>
            {({ items, total }) =>
              items.length === 0 ? (
                <p className="muted">No bookings yet.</p>
              ) : (
                <>
                  <ul className="mini-list">
                    {items.map((booking) => (
                      <li key={booking.reference}>
                        <button type="button" onClick={() => openBooking(booking.reference)}>
                          <span>
                            <strong>{booking.service.name}</strong>
                            <small>
                              {friendlyDay(dayOf(booking.starts_at), today)},{" "}
                              {timeLabel(booking.starts_at)}
                            </small>
                          </span>
                          <StatusTag status={booking.status} />
                        </button>
                      </li>
                    ))}
                  </ul>
                  {total > items.length && (
                    <p className="muted">
                      The latest {items.length} of {count(total, "booking")}.
                    </p>
                  )}
                </>
              )
            }
          </Loaded>
        </section>
      )}
      {editing && customer && (
        <CustomerForm
          customer={customer}
          onClose={() => setEditing(false)}
          onSaved={() => setEditing(false)}
        />
      )}
    </Dialog>
  );
}

function CustomerForm({
  customer,
  onClose,
  onSaved,
}: {
  customer?: Customer;
  onClose: () => void;
  onSaved: (customer: Customer) => void;
}) {
  const settings = useSettings();
  const [form, setForm] = useState({
    name: customer?.name ?? "",
    mobile_number: fullMobile(customer?.mobile_number ?? "", settings),
    email: customer?.email ?? "",
    address: customer?.address ?? "",
  });
  const { email: _, ...changeable } = form;
  const save = useSave(
    () =>
      customer
        ? api<Customer>("PATCH", `/admin/customers/${customer.id}`, { body: changeable })
        : api<Customer>("POST", "/admin/customers", { body: form }),
    (saved) => {
      toast(customer ? "Changes saved." : `${saved.name} added.`);
      onSaved(saved);
    },
  );
  const checks = useChecks(
    {
      name: personName(form.name),
      mobile_number: mobile(settings)(form.mobile_number),
      email: customer ? undefined : email(form.email),
      address: text(5, 500)(form.address),
    },
    save.error,
  );

  return (
    <Dialog
      title={customer ? "Edit customer" : "Add customer"}
      onClose={onClose}
      footer={
        <>
          <Button onClick={onClose}>Close without saving</Button>
          <Button look="main" type="submit" form="customer" busy={save.isPending}>
            {customer ? "Save changes" : "Add customer"}
          </Button>
        </>
      }
    >
      <Form
        id="customer"
        className="form form-grid"
        onSubmit={() => checks.pass() && save.mutate(undefined)}
        error={save.error}
      >
        <Field label="Full name" {...checks.at("name")}>
          {(props) => (
            <input
              {...props}
              type="text"
              maxLength={100}
              value={form.name}
              onChange={(event) => setForm({ ...form, name: onlyName(event.target.value) })}
            />
          )}
        </Field>
        <Field label="Mobile number" {...checks.at("mobile_number")}>
          {(props) => (
            <MobileInput
              {...props}
              value={form.mobile_number}
              onChange={(mobile_number) => setForm({ ...form, mobile_number })}
            />
          )}
        </Field>
        <Field
          label="Email"
          {...checks.at("email")}
          hint={
            customer
              ? "This is how the customer logs in, so nobody can change it."
              : "The customer logs in with this address. It cannot be changed later."
          }
          wide
        >
          {(props) => (
            <input
              {...props}
              type="email"
              value={form.email}
              disabled={Boolean(customer)}
              onChange={(event) => setForm({ ...form, email: onlyEmail(event.target.value) })}
            />
          )}
        </Field>
        <Field label="Address" {...checks.at("address")} wide>
          {(props) => (
            <input
              {...props}
              type="text"
              maxLength={500}
              value={form.address}
              onChange={(event) => setForm({ ...form, address: event.target.value })}
            />
          )}
        </Field>
      </Form>
    </Dialog>
  );
}
