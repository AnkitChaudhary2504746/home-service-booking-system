import { useState } from "react";
import { api } from "../../api/client";
import { useSave } from "../../api/hooks";
import type { Access, Area, Role } from "../../api/types";
import { Dialog } from "../../ui/Dialog";
import { text } from "../../lib/checks";
import { Field, Form } from "../../ui/Form";
import { Button, Choices, type Option } from "../../ui/parts";
import { toast } from "../../ui/Toasts";
import { useChecks } from "../../ui/useChecks";

/** TypeScript refuses this list if an area of the API is missing. */
const AREAS: Record<Area, { label: string; manage: string }> = {
  bookings: { label: "Bookings", manage: "Add, move, assign and cancel bookings" },
  customers: { label: "Customers", manage: "Add customers and change their details" },
  providers: { label: "Providers", manage: "Add providers, working hours and time off" },
  services: { label: "Services", manage: "Change services, prices and categories" },
  emails: { label: "Emails", manage: "Send emails again and change their wording" },
  settings: { label: "Settings", manage: "Change the business settings" },
};
const NAMES = Object.keys(AREAS) as Area[];
const LEVELS: Option<Access>[] = [
  { value: "none", label: "No access" },
  { value: "view", label: "View" },
  { value: "manage", label: "Manage" },
];

const listed = (names: string[]) =>
  names.length > 1 ? `${names.slice(0, -1).join(", ")} and ${names.at(-1)}` : names.join();

/** Such as "Manages bookings and customers. Sees services." */
export function summaryOf({ full_access, permissions }: Role): string {
  if (full_access) return "Can do everything, and manages people and roles.";
  const areas = (level: Access) =>
    listed(NAMES.filter((name) => permissions[name] === level));
  const parts = [
    areas("manage") && `Manages ${areas("manage")}.`,
    areas("view") && `Sees ${areas("view")}.`,
  ];
  return parts.filter(Boolean).join(" ") || "Can only log in.";
}

const NOTHING = Object.fromEntries(NAMES.map((name) => [name, "none"])) as Role["permissions"];

export function RoleForm({ role, onClose }: { role?: Role; onClose: () => void }) {
  const [name, setName] = useState(role?.name ?? "");
  const [permissions, setPermissions] = useState(role?.permissions ?? NOTHING);
  const save = useSave(
    () => {
      const body = { name, permissions };
      return role
        ? api<Role>("PATCH", `/admin/roles/${role.id}`, { body })
        : api<Role>("POST", "/admin/roles", { body });
    },
    (saved) => {
      toast(role ? "Role saved. It counts at once." : `${saved.name} added. Now give it to people.`);
      onClose();
    },
  );
  const checks = useChecks({ name: text(2, 50)(name) }, save.error);

  return (
    <Dialog
      title={role ? `Edit role ${role.name}` : "Add role"}
      onClose={onClose}
      footer={
        <>
          <Button onClick={onClose}>Close without saving</Button>
          <Button look="main" type="submit" form="role" busy={save.isPending}>
            {role ? "Save role" : "Add role"}
          </Button>
        </>
      }
    >
      <Form
        id="role"
        onSubmit={() => checks.pass() && save.mutate(undefined)}
        error={save.error}
      >
        <Field label="Name" hint="Such as Reception or HR." {...checks.at("name")}>
          {(props) => (
            <input
              {...props}
              type="text"
              maxLength={50}
              value={name}
              onChange={(event) => setName(event.target.value)}
            />
          )}
        </Field>
        <ul className="role-areas" aria-label="What this role may do">
          {NAMES.map((area) => (
            <li key={area}>
              <span>
                <strong>{AREAS[area].label}</strong>
                <small>{AREAS[area].manage}</small>
              </span>
              <Choices
                label={AREAS[area].label}
                options={LEVELS}
                value={permissions[area]}
                onChange={(level) => setPermissions((now) => ({ ...now, [area]: level }))}
              />
            </li>
          ))}
        </ul>
        <p className="field-note">
          "View" shows everything in this area without changing it. "Manage" can do both. Only
          admins can see this Team page.
        </p>
      </Form>
    </Dialog>
  );
}
