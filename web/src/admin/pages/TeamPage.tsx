import { Plus } from "lucide-react";
import { useState } from "react";
import { useMe } from "../../api/access";
import { api } from "../../api/client";
import { useGet, useSave } from "../../api/hooks";
import type { Admin, Page, Role } from "../../api/types";
import { count } from "../../lib/format";
import { Confirm } from "../../ui/Confirm";
import { Dialog } from "../../ui/Dialog";
import { email, onlyEmail, onlyName, password, personName } from "../../lib/checks";
import { ErrorNote, Field, fieldError, Form } from "../../ui/Form";
import { useChecks } from "../../ui/useChecks";
import { ActiveTag, Avatar, Button, Loaded, PageHeader, Tag } from "../../ui/parts";
import { toast } from "../../ui/Toasts";
import { RoleForm, summaryOf } from "./RoleForm";

export function TeamPage() {
  const people = useGet<Page<Admin>>("/admin/admins", { limit: 100 });
  const roles = useGet<Role[]>("/admin/roles");
  return (
    <>
      <title>Team | Admin</title>
      <PageHeader title="Team" intro="Who can log in here, and what each role may do." />
      <div className="team">
        <Loaded query={roles}>
          {(allRoles) => (
            <Loaded query={people}>
              {({ items }) => (
                <>
                  <People people={items} roles={allRoles} />
                  <Roles roles={allRoles} people={items} />
                </>
              )}
            </Loaded>
          )}
        </Loaded>
      </div>
    </>
  );
}

function People({ people, roles }: { people: Admin[]; roles: Role[] }) {
  const me = useMe();
  const [adding, setAdding] = useState(false);
  const [editing, setEditing] = useState<Admin | null>(null);
  const [resetting, setResetting] = useState<Admin | null>(null);
  const [deactivating, setDeactivating] = useState<Admin | null>(null);
  const setActive = useSave(
    ({ id, is_active }: { id: number; is_active: boolean }) =>
      api<Admin>("PATCH", `/admin/admins/${id}`, { body: { is_active } }),
    (person) => {
      setDeactivating(null);
      toast(`${person.name} ${person.is_active ? "can log in again" : "cannot log in any more"}.`);
    },
  );

  return (
    <section className="card">
      <div className="card-head">
        <h2>People</h2>
        <Button look="main" icon={<Plus aria-hidden />} onClick={() => setAdding(true)}>
          Add person
        </Button>
      </div>
      {!deactivating && <ErrorNote error={setActive.error} />}
      <ul className="plain-list">
        {people.map((person) => (
          <li key={person.id}>
            <span className="with-avatar">
              <Avatar name={person.name} />
              <span>
                <strong>
                  {person.name}
                  {person.id === me.id && " (you)"}
                </strong>
                <small className="break">{person.email}</small>
              </span>
            </span>
            <span className="person-tags">
              <Tag tone={person.role.full_access ? "teal" : "blue"}>{person.role.name}</Tag>
              {!person.is_active && <ActiveTag active={false} />}
            </span>
            <span className="row-actions">
              <Button look="quiet" onClick={() => setEditing(person)}>
                Edit
              </Button>
              {person.id !== me.id && (
                <>
                  <Button look="quiet" onClick={() => setResetting(person)}>
                    New password
                  </Button>
                  {person.is_active ? (
                    <Button look="quiet" onClick={() => setDeactivating(person)}>
                      Deactivate
                    </Button>
                  ) : (
                    <Button
                      look="quiet"
                      disabled={setActive.isPending}
                      onClick={() => setActive.mutate({ id: person.id, is_active: true })}
                    >
                      Activate
                    </Button>
                  )}
                </>
              )}
            </span>
          </li>
        ))}
      </ul>
      {adding && <NewPerson roles={roles} onClose={() => setAdding(false)} />}
      {editing && (
        <EditPerson
          person={editing}
          isMe={editing.id === me.id}
          roles={roles}
          onClose={() => setEditing(null)}
        />
      )}
      {resetting && <NewPassword person={resetting} onClose={() => setResetting(null)} />}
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

function RoleField({
  roles,
  value,
  onChange,
  error,
  disabled,
}: {
  roles: Role[];
  value: string;
  onChange: (value: string) => void;
  error?: string;
  disabled?: boolean;
}) {
  const role = roles.find((item) => String(item.id) === value);
  const hint = disabled ? "Nobody can change their own role." : role && summaryOf(role);
  return (
    <Field label="Role" error={error} hint={hint}>
      {(props) => (
        <select
          {...props}
          value={value}
          disabled={disabled}
          onChange={(event) => onChange(event.target.value)}
        >
          <option value="" disabled>
            Choose a role
          </option>
          {roles.map(({ id, name }) => (
            <option key={id} value={id}>
              {name}
            </option>
          ))}
        </select>
      )}
    </Field>
  );
}

const closeButton = (onClose: () => void) => (
  <Button onClick={onClose}>Close without saving</Button>
);

function NewPerson({ roles, onClose }: { roles: Role[]; onClose: () => void }) {
  // No role is chosen at first: full access must never be given by accident.
  const [form, setForm] = useState({ name: "", email: "", role_id: "", password: "" });
  const save = useSave(
    () => api<Admin>("POST", "/admin/admins", { body: { ...form, role_id: form.role_id || null } }),
    (person) => {
      toast(`${person.name} can log in now.`);
      onClose();
    },
  );
  const checks = useChecks(
    {
      name: personName(form.name),
      email: email(form.email),
      password: password(form.password),
    },
    save.error,
  );
  const allowed = { name: onlyName, email: onlyEmail, password: (typed: string) => typed };
  const input = (name: "name" | "email" | "password", label: string, hint?: string) => (
    <Field label={label} hint={hint} {...checks.at(name)}>
      {(props) => (
        <input
          {...props}
          type={name === "name" ? "text" : name}
          autoComplete={name === "password" ? "new-password" : "off"}
          value={form[name]}
          onChange={(event) => setForm({ ...form, [name]: allowed[name](event.target.value) })}
        />
      )}
    </Field>
  );
  return (
    <Dialog
      title="Add person"
      size="small"
      onClose={onClose}
      footer={
        <>
          {closeButton(onClose)}
          <Button
            look="main"
            type="submit"
            form="person"
            busy={save.isPending}
            disabled={!form.role_id}
          >
            Add person
          </Button>
        </>
      }
    >
      <Form
        id="person"
        onSubmit={() => checks.pass() && form.role_id && save.mutate(undefined)}
        error={save.error}
      >
        {input("name", "Full name")}
        {input("email", "Email", "They log in with it.")}
        <RoleField
          roles={roles}
          value={form.role_id}
          onChange={(role_id) => setForm({ ...form, role_id })}
          error={fieldError(save.error, "role_id")}
        />
        {input(
          "password",
          "First password",
          "At least 10 characters. Ask them to change it after the first login.",
        )}
      </Form>
    </Dialog>
  );
}

function EditPerson({
  person,
  isMe,
  roles,
  onClose,
}: {
  person: Admin;
  isMe: boolean;
  roles: Role[];
  onClose: () => void;
}) {
  const [name, setName] = useState(person.name);
  const [roleId, setRoleId] = useState(String(person.role.id));
  const save = useSave(
    () =>
      api<Admin>("PATCH", `/admin/admins/${person.id}`, {
        body: { name, ...(!isMe && { role_id: roleId }) },
      }),
    (saved) => {
      toast(
        saved.role.id === person.role.id ? "Changes saved." : `${saved.name} is ${saved.role.name} now.`,
      );
      onClose();
    },
  );
  const checks = useChecks({ name: personName(name) }, save.error);
  return (
    <Dialog
      title={`Edit ${person.name}`}
      size="small"
      onClose={onClose}
      footer={
        <>
          {closeButton(onClose)}
          <Button look="main" type="submit" form="person" busy={save.isPending}>
            Save changes
          </Button>
        </>
      }
    >
      <Form
        id="person"
        onSubmit={() => checks.pass() && save.mutate(undefined)}
        error={save.error}
      >
        <Field label="Full name" {...checks.at("name")}>
          {(props) => (
            <input
              {...props}
              type="text"
              value={name}
              onChange={(event) => setName(onlyName(event.target.value))}
            />
          )}
        </Field>
        <RoleField
          roles={roles}
          value={roleId}
          onChange={setRoleId}
          error={fieldError(save.error, "role_id")}
          disabled={isMe}
        />
      </Form>
    </Dialog>
  );
}

function NewPassword({ person, onClose }: { person: Admin; onClose: () => void }) {
  const [typed, setTyped] = useState("");
  const save = useSave(
    () => api<Admin>("PATCH", `/admin/admins/${person.id}`, { body: { password: typed } }),
    (saved) => {
      toast(`New password set for ${saved.name}.`);
      onClose();
    },
  );
  const checks = useChecks({ password: password(typed) }, save.error);
  return (
    <Dialog
      title={`New password for ${person.name}`}
      size="small"
      onClose={onClose}
      footer={
        <>
          {closeButton(onClose)}
          <Button look="main" type="submit" form="person" busy={save.isPending}>
            Set password
          </Button>
        </>
      }
    >
      <Form
        id="person"
        onSubmit={() => checks.pass() && save.mutate(undefined)}
        error={save.error}
      >
        <Field
          label="New password"
          hint="At least 10 characters. They are logged out everywhere."
          {...checks.at("password")}
        >
          {(props) => (
            <input
              {...props}
              type="password"
              autoComplete="new-password"
              value={typed}
              onChange={(event) => setTyped(event.target.value)}
            />
          )}
        </Field>
      </Form>
    </Dialog>
  );
}

function Roles({ roles, people }: { roles: Role[]; people: Admin[] }) {
  const [editing, setEditing] = useState<Role | "new" | null>(null);
  const [deleting, setDeleting] = useState<Role | null>(null);
  const remove = useSave(
    (role: Role) => api<void>("DELETE", `/admin/roles/${role.id}`),
    (_, role) => {
      setDeleting(null);
      toast(`${role.name} is deleted.`);
    },
  );
  const holders = (role: Role) => people.filter((person) => person.role.id === role.id).length;

  return (
    <section className="card">
      <div className="card-head">
        <h2>Roles</h2>
        <Button icon={<Plus aria-hidden />} onClick={() => setEditing("new")}>
          Add role
        </Button>
      </div>
      <ul className="plain-list">
        {roles.map((role) => (
          <li key={role.id}>
            <span>
              <strong>{role.name}</strong>
              <small>{summaryOf(role)}</small>
              <small>{holders(role) === 0 ? "Nobody has it" : count(holders(role), "person", "people")}</small>
            </span>
            {!role.full_access && (
              <span className="row-actions">
                <Button look="quiet" onClick={() => setEditing(role)}>
                  Edit
                </Button>
                <Button
                  look="quiet"
                  disabled={holders(role) > 0}
                  title={holders(role) > 0 ? "Give its people another role first" : undefined}
                  onClick={() => setDeleting(role)}
                >
                  Delete
                </Button>
              </span>
            )}
          </li>
        ))}
      </ul>
      {editing && (
        <RoleForm
          role={editing === "new" ? undefined : editing}
          onClose={() => setEditing(null)}
        />
      )}
      {deleting && (
        <Confirm
          title={`Delete the role ${deleting.name}?`}
          confirm="Delete role"
          busy={remove.isPending}
          error={remove.error}
          onConfirm={() => remove.mutate(deleting)}
          onClose={() => {
            remove.reset();
            setDeleting(null);
          }}
        >
          <p>Nobody has this role. This cannot be undone.</p>
        </Confirm>
      )}
    </section>
  );
}
