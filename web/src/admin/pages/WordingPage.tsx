import { useRef, useState } from "react";
import { NavLink, useParams } from "react-router";
import { useCan, useMe } from "../../api/access";
import { api } from "../../api/client";
import { useGet, useSave, useSettings } from "../../api/hooks";
import type { EmailKind, EmailTemplate } from "../../api/types";
import { addDays, dayOf, longDay, nowIn } from "../../lib/time";
import { fillIn, unknownPlaceholders } from "../../lib/template";
import { UnsavedGuard } from "../../ui/Confirm";
import { Field, fieldError, Form, Switch } from "../../ui/Form";
import { Button, Loaded, PageHeader, Tag } from "../../ui/parts";
import { toast } from "../../ui/Toasts";
import { ALWAYS_SENT, EMAIL_KINDS, EmailTabs, KINDS } from "./emailKinds";
import { NotFoundPage } from "./NotFoundPage";

export function WordingPage() {
  const { kind = "" } = useParams();
  const templates = useGet<EmailTemplate[]>("/admin/email-templates");
  if (!KINDS.includes(kind as EmailKind)) return <NotFoundPage />;

  return (
    <>
      <title>Email wording | Admin</title>
      <PageHeader title="Emails" />
      <EmailTabs />
      <Loaded query={templates} rows={6}>
        {(items) => {
          const template = items.find((item) => item.kind === kind);
          return (
            <div className="wording">
              <nav className="wording-kinds" aria-label="Kind of email">
                {KINDS.map((item) => (
                  <NavLink key={item} to={`/emails/wording/${item}`}>
                    {EMAIL_KINDS[item].label}
                    {items.some((other) => other.kind === item && !other.is_active) && (
                      <Tag>Off</Tag>
                    )}
                  </NavLink>
                ))}
              </nav>
              {template && <Editor key={kind} template={template} />}
            </div>
          );
        }}
      </Loaded>
    </>
  );
}

function Editor({ template }: { template: EmailTemplate }) {
  const { company_name, currency, timezone } = useSettings();
  const canWrite = useCan()("emails", "manage");
  // Whoever writes these emails could send the code somewhere else.
  const { role } = useMe();
  const isProtected = template.placeholders.includes("code") && !role.full_access;
  const canChange = canWrite && !isProtected;
  const [subject, setSubject] = useState(template.subject);
  const [body, setBody] = useState(template.body);
  const [isActive, setIsActive] = useState(template.is_active);
  const lastField = useRef<HTMLInputElement | HTMLTextAreaElement | null>(null);

  const changes = {
    ...(subject !== template.subject && { subject }),
    ...(body !== template.body && { body }),
    ...(isActive !== template.is_active && { is_active: isActive }),
  };
  const changed = Object.keys(changes).length > 0;
  const save = useSave(
    () => api<EmailTemplate>("PATCH", `/admin/email-templates/${template.kind}`, { body: changes }),
    (saved) => {
      // The server trims spaces at the ends.
      setSubject(saved.subject);
      setBody(saved.body);
      toast("Wording saved. New emails use it from now on.");
    },
  );

  const tomorrow = addDays(dayOf(nowIn(timezone)), 1);
  const examples: Record<string, string> = {
    company: company_name,
    customer_name: "Asha Patel",
    booking_id: `BK-${tomorrow.slice(0, 4)}-00125`,
    service: "Tap repair",
    provider: "Ravi Kumar",
    // Written the way the server writes it: "Friday, 25 December 2026".
    date: `${longDay(tomorrow).replace(" ", ", ")} ${tomorrow.slice(0, 4)}`,
    time: "10:00 AM",
    address: "12 Garden Road",
    price: "499.00",
    currency,
    status: "in progress",
    code: "482915",
    valid_minutes: "10",
  };
  const unknown = unknownPlaceholders(`${subject}\n${body}`, template.placeholders);

  const insert = (name: string) => {
    const field = lastField.current;
    const isSubject = field instanceof HTMLInputElement;
    const text = isSubject ? subject : body;
    const start = field?.selectionStart ?? text.length;
    const end = field?.selectionEnd ?? start;
    const added = `{${name}}`;
    const next = text.slice(0, start) + added + text.slice(end);
    if (isSubject) setSubject(next);
    else setBody(next);
    requestAnimationFrame(() => {
      field?.focus();
      field?.setSelectionRange(start + added.length, start + added.length);
    });
  };

  return (
    <div className="wording-editor">
      <Form onSubmit={() => save.mutate(undefined)} error={save.error}>
        <div className="card-head">
          <div>
            <h2>{EMAIL_KINDS[template.kind].label}</h2>
            <p className="muted">{EMAIL_KINDS[template.kind].when}</p>
          </div>
          {!ALWAYS_SENT.includes(template.kind) && (
            <Switch
              label="Send this email"
              checked={isActive}
              disabled={!canChange}
              onChange={setIsActive}
            />
          )}
        </div>
        {canWrite && isProtected && (
          <p className="note">
            This email contains a secret code, so only people with full access can change it.
          </p>
        )}
        <Field label="Subject" error={fieldError(save.error, "subject")}>
          {(props) => (
            <input
              {...props}
              type="text"
              maxLength={200}
              readOnly={!canChange}
              value={subject}
              onFocus={(event) => (lastField.current = event.target)}
              onChange={(event) => setSubject(event.target.value)}
            />
          )}
        </Field>
        <Field label="Text" error={fieldError(save.error, "body")}>
          {(props) => (
            <textarea
              {...props}
              ref={(element) => {
                lastField.current ??= element;
              }}
              rows={15}
              maxLength={5000}
              readOnly={!canChange}
              value={body}
              onFocus={(event) => (lastField.current = event.target)}
              onChange={(event) => setBody(event.target.value)}
            />
          )}
        </Field>
        {canChange && (
          <div className="placeholders" role="group" aria-label="Insert booking details">
            <p className="field-note">Click to insert a detail that is different in every email:</p>
            {template.placeholders.map((name) => (
              <button key={name} type="button" onClick={() => insert(name)}>
                {name.replaceAll("_", " ")}
              </button>
            ))}
          </div>
        )}
        {unknown.length > 0 && (
          <p className="note note-error" role="alert">
            Not known here: {unknown.map((name) => `{${name}}`).join(", ")}. Use the buttons above.
          </p>
        )}
        {canChange && (
          <div className="form-actions">
            <Button
              type="submit"
              look="main"
              busy={save.isPending}
              disabled={!changed || unknown.length > 0}
            >
              Save wording
            </Button>
            {changed && (
              <Button
                onClick={() => {
                  setSubject(template.subject);
                  setBody(template.body);
                  setIsActive(template.is_active);
                  save.reset();
                }}
              >
                Undo changes
              </Button>
            )}
          </div>
        )}
      </Form>
      <section className="preview" aria-label="Preview">
        <p className="muted">How it looks, with example details</p>
        <div className="letter">
          <strong>{fillIn(subject, examples)}</strong>
          <div className="typed-text">{fillIn(body, examples)}</div>
        </div>
      </section>
      <UnsavedGuard when={changed} />
    </div>
  );
}
