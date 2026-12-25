import { Plus } from "lucide-react";
import { useState } from "react";
import { api } from "../../api/client";
import { useGet, useSave, useSettings } from "../../api/hooks";
import { session } from "../../api/session";
import type { Admin, AdminToken, BusinessSettings, Page } from "../../api/types";
import { durationLabel } from "../../lib/time";
import { Confirm, UnsavedGuard } from "../../ui/Confirm";
import { Dialog } from "../../ui/Dialog";
import { ErrorNote, Field, fieldError, Form } from "../../ui/Form";
import { ActiveTag, Avatar, Button, Loaded, PageHeader } from "../../ui/parts";
import { toast } from "../../ui/Toasts";

export function SettingsPage() {
  return (
    <>
      <title>Settings | Admin</title>
      <PageHeader title="Settings" />
      <div className="settings">
        <Business />
        <Admins />
        <MyPassword />
      </div>
    </>
  );
}

/** Some browsers still list the old name of a zone; the server knows both. */
const ZONES = [
  ...new Set(
    Intl.supportedValuesOf("timeZone").map((zone) =>
      zone === "Asia/Calcutta" ? "Asia/Kolkata" : zone,
    ),
  ),
].sort();
const CURRENCIES = Intl.supportedValuesOf("currency");
const currencyNames = new Intl.DisplayNames("en", { type: "currency" });

const withCurrent = (list: string[], current: string) =>
  list.includes(current) ? list : [current, ...list];

function Business() {
  const settings = useSettings();
  const saved = {
    company_name: settings.company_name,
    currency: settings.currency,
    timezone: settings.timezone,
    slot_interval_minutes: String(settings.slot_interval_minutes),
    customer_change_notice_minutes: String(settings.customer_change_notice_minutes),
    booking_headline: settings.booking_headline,
    booking_intro: settings.booking_intro,
    contact_phone: settings.contact_phone,
    contact_email: settings.contact_email,
  };
  const [edited, setEdited] = useState<Partial<typeof saved>>({});
  const form = { ...saved, ...edited };
  const changes = Object.fromEntries(
    Object.entries(edited).filter(([name, value]) => value !== saved[name as keyof typeof saved]),
  );
  const changed = Object.keys(changes).length > 0;
  const save = useSave(
    () => api<BusinessSettings>("PATCH", "/admin/settings", { body: changes }),
    () => {
      setEdited({});
      toast("Settings saved.");
    },
  );
  const error = (name: string) => fieldError(save.error, name);
  const set = (name: keyof typeof saved) => (event: { target: { value: string } }) =>
    setEdited({ ...edited, [name]: event.target.value });

  return (
    <section className="card">
      <h2>Business</h2>
      <Form
        className="form form-grid"
        onSubmit={() => save.mutate(undefined)}
        error={save.error}
      >
        <Field
          label="Company name"
          error={error("company_name")}
          hint="Shown to customers on the booking page and in every email."
          wide
        >
          {(props) => (
            <input
              {...props}
              type="text"
              value={form.company_name}
              onChange={set("company_name")}
            />
          )}
        </Field>
        <Field label="Time zone" error={error("timezone")}>
          {(props) => (
            <select {...props} value={form.timezone} onChange={set("timezone")}>
              {withCurrent(ZONES, saved.timezone).map((zone) => (
                <option key={zone} value={zone}>
                  {zone.replaceAll("_", " ")}
                </option>
              ))}
            </select>
          )}
        </Field>
        <Field label="Currency" error={error("currency")}>
          {(props) => (
            <select {...props} value={form.currency} onChange={set("currency")}>
              {withCurrent(CURRENCIES, saved.currency).map((code) => (
                <option key={code} value={code}>
                  {code}, {currencyNames.of(code)}
                </option>
              ))}
            </select>
          )}
        </Field>
        <Field
          label="A start time every (minutes)"
          error={error("slot_interval_minutes")}
          hint="With 30, customers can choose 9:00, 9:30, 10:00 and so on."
        >
          {(props) => (
            <input
              {...props}
              type="text"
              inputMode="numeric"
              value={form.slot_interval_minutes}
              onChange={set("slot_interval_minutes")}
            />
          )}
        </Field>
        <Field
          label="Customers can change until (minutes)"
          error={error("customer_change_notice_minutes")}
          hint={noticeHint(form.customer_change_notice_minutes)}
        >
          {(props) => (
            <input
              {...props}
              type="text"
              inputMode="numeric"
              value={form.customer_change_notice_minutes}
              onChange={set("customer_change_notice_minutes")}
            />
          )}
        </Field>
        <Field label="Headline of the booking page" error={error("booking_headline")} wide>
          {(props) => (
            <input
              {...props}
              type="text"
              maxLength={100}
              value={form.booking_headline}
              onChange={set("booking_headline")}
            />
          )}
        </Field>
        <Field label="Text below the headline" error={error("booking_intro")} optional wide>
          {(props) => (
            <textarea
              {...props}
              rows={2}
              maxLength={300}
              value={form.booking_intro}
              onChange={set("booking_intro")}
            />
          )}
        </Field>
        <Field
          label="Phone for customers"
          error={error("contact_phone")}
          hint="Shown at the end of the booking page."
          optional
        >
          {(props) => (
            <input
              {...props}
              type="tel"
              value={form.contact_phone}
              onChange={set("contact_phone")}
            />
          )}
        </Field>
        <Field
          label="Email for customers"
          error={error("contact_email")}
          hint="Shown at the end of the booking page."
          optional
        >
          {(props) => (
            <input
              {...props}
              type="email"
              value={form.contact_email}
              onChange={set("contact_email")}
            />
          )}
        </Field>
        <div className="form-actions field-wide">
          <Button type="submit" look="main" busy={save.isPending} disabled={!changed}>
            Save settings
          </Button>
          {changed && (
            <Button
              onClick={() => {
                setEdited({});
                save.reset();
              }}
            >
              Undo changes
            </Button>
          )}
        </div>
      </Form>
      <UnsavedGuard when={changed} />
    </section>
  );
}

function noticeHint(value: string): string {
  const minutes = Number(value);
  if (!/^\d+$/.test(value)) return "Admins can always make changes.";
  return minutes === 0
    ? "Customers can move or cancel until the visit starts."
    : `Customers can move or cancel until ${durationLabel(minutes)} before. Admins always can.`;
}

function Admins() {
  const me = useGet<Admin>("/admin/me");
  const admins = useGet<Page<Admin>>("/admin/admins", { limit: 100 });
  const [adding, setAdding] = useState(false);
  const [resetting, setResetting] = useState<Admin | null>(null);
  const [deactivating, setDeactivating] = useState<Admin | null>(null);
  const setActive = useSave(
    ({ id, is_active }: { id: number; is_active: boolean }) =>
      api<Admin>("PATCH", `/admin/admins/${id}`, { body: { is_active } }),
    (admin) => {
      setDeactivating(null);
      toast(`${admin.name} ${admin.is_active ? "can log in again" : "cannot log in any more"}.`);
    },
  );

  return (
    <section className="card">
      <div className="card-head">
        <div>
          <h2>Admins</h2>
          <p className="muted">Every admin can see and change everything.</p>
        </div>
        <Button icon={<Plus aria-hidden />} onClick={() => setAdding(true)}>
          Add admin
        </Button>
      </div>
      {!deactivating && <ErrorNote error={setActive.error} />}
      <Loaded query={admins} rows={2}>
        {({ items }) => (
          <ul className="plain-list">
            {items.map((admin) => (
              <li key={admin.id}>
                <span className="with-avatar">
                  <Avatar name={admin.name} />
                  <span>
                    <strong>
                      {admin.name}
                      {admin.id === me.data?.id && " (you)"}
                    </strong>
                    <small>{admin.email}</small>
                  </span>
                </span>
                {!admin.is_active && <ActiveTag active={false} />}
                {me.data && admin.id !== me.data.id && (
                  <span className="row-actions">
                    <Button look="quiet" onClick={() => setResetting(admin)}>
                      New password
                    </Button>
                    {admin.is_active ? (
                      <Button look="quiet" onClick={() => setDeactivating(admin)}>
                        Deactivate
                      </Button>
                    ) : (
                      <Button
                        look="quiet"
                        disabled={setActive.isPending}
                        onClick={() => setActive.mutate({ id: admin.id, is_active: true })}
                      >
                        Activate
                      </Button>
                    )}
                  </span>
                )}
              </li>
            ))}
          </ul>
        )}
      </Loaded>
      {adding && <AdminForm onClose={() => setAdding(false)} />}
      {resetting && <AdminForm admin={resetting} onClose={() => setResetting(null)} />}
      {deactivating && (
        <Confirm
          title={`Deactivate ${deactivating.name}?`}
          confirm="Deactivate"
          busy={setActive.isPending}
          error={setActive.error}
          onConfirm={() => setActive.mutate({ id: deactivating.id, is_active: false })}
          onClose={() => {
            setActive.reset();
            setDeactivating(null);
          }}
        >
          <p>They are logged out at once and cannot log in. You can activate them again.</p>
        </Confirm>
      )}
    </section>
  );
}

/** Adds an admin, or sets a new password for an existing one. */
function AdminForm({ admin, onClose }: { admin?: Admin; onClose: () => void }) {
  const [form, setForm] = useState({ name: "", email: "", password: "" });
  const save = useSave(
    () =>
      admin
        ? api<Admin>("PATCH", `/admin/admins/${admin.id}`, { body: { password: form.password } })
        : api<Admin>("POST", "/admin/admins", { body: form }),
    (saved) => {
      toast(admin ? `New password set for ${saved.name}.` : `${saved.name} can log in now.`);
      onClose();
    },
  );
  const input = (name: keyof typeof form, label: string, type: string, hint?: string) => (
    <Field label={label} hint={hint} error={fieldError(save.error, name)}>
      {(props) => (
        <input
          {...props}
          type={type}
          autoComplete={type === "password" ? "new-password" : "off"}
          value={form[name]}
          onChange={(event) => setForm({ ...form, [name]: event.target.value })}
        />
      )}
    </Field>
  );
  const title = admin ? `New password for ${admin.name}` : "Add admin";
  return (
    <Dialog
      title={title}
      size="small"
      onClose={onClose}
      footer={
        <>
          <Button onClick={onClose}>Close without saving</Button>
          <Button look="main" type="submit" form="admin" busy={save.isPending}>
            {admin ? "Set password" : "Add admin"}
          </Button>
        </>
      }
    >
      <Form id="admin" onSubmit={() => save.mutate(undefined)} error={save.error}>
        {!admin && input("name", "Full name", "text")}
        {!admin && input("email", "Email", "email")}
        {input(
          "password",
          admin ? "New password" : "First password",
          "password",
          admin
            ? "At least 10 characters. They are logged out everywhere."
            : "At least 10 characters. Ask them to change it after the first login.",
        )}
      </Form>
    </Dialog>
  );
}

function MyPassword() {
  const [form, setForm] = useState({ current_password: "", new_password: "" });
  const save = useSave(
    async () => {
      const token = await api<AdminToken>("POST", "/admin/me/password", { body: form });
      session.start(token); // The old login has just ended; this keeps the admin logged in.
      return token;
    },
    () => {
      setForm({ current_password: "", new_password: "" });
      toast("Password changed. You are logged out everywhere else.");
    },
  );
  const input = (name: keyof typeof form, label: string, complete: string, hint?: string) => (
    <Field label={label} hint={hint} error={fieldError(save.error, name)}>
      {(props) => (
        <input
          {...props}
          type="password"
          autoComplete={complete}
          value={form[name]}
          onChange={(event) => setForm({ ...form, [name]: event.target.value })}
        />
      )}
    </Field>
  );
  return (
    <section className="card">
      <h2>Your password</h2>
      <Form
        className="form form-grid"
        onSubmit={() => save.mutate(undefined)}
        error={save.error}
      >
        {input("current_password", "Current password", "current-password")}
        {input("new_password", "New password", "new-password", "At least 10 characters.")}
        <div className="form-actions field-wide">
          <Button
            type="submit"
            busy={save.isPending}
            disabled={!form.current_password || !form.new_password}
          >
            Change password
          </Button>
        </div>
      </Form>
    </section>
  );
}
