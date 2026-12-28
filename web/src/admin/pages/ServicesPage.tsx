import { Plus, Wrench } from "lucide-react";
import { useState } from "react";
import { useCan } from "../../api/access";
import { api } from "../../api/client";
import { useGet, useSave, useSettings } from "../../api/hooks";
import type { Category, Page, Service } from "../../api/types";
import { onlyAmount, onlyDigits, price, text, whole } from "../../lib/checks";
import { count, money } from "../../lib/format";
import { durationLabel } from "../../lib/time";
import { Dialog } from "../../ui/Dialog";
import { ErrorNote, Field, Form, Switch } from "../../ui/Form";
import { ActiveTag, Button, Empty, Loaded, PageHeader, Pager, SearchBox } from "../../ui/parts";
import { toast } from "../../ui/Toasts";
import { useChecks } from "../../ui/useChecks";
import { useFilters } from "../panels";

const SIZE = 100;

export function ServicesPage() {
  const { currency } = useSettings();
  const { get, setFilters, page, setPage } = useFilters();
  const [editing, setEditing] = useState<Service | "new" | null>(null);
  const [showCategories, setShowCategories] = useState(false);
  const search = get("search");
  const canChange = useCan()("services", "manage");
  const services = useGet<Page<Service>>(
    "/admin/services",
    { search, limit: SIZE, offset: page * SIZE },
    { keepPrevious: true },
  );
  const categories = useGet<Page<Category>>("/admin/categories", { limit: 100 });
  const setActive = useSave(
    ({ id, is_active }: { id: number; is_active: boolean }) =>
      api<Service>("PATCH", `/admin/services/${id}`, { body: { is_active } }),
    (service) =>
      toast(`${service.name} is ${service.is_active ? "bookable" : "hidden from customers"}.`),
  );

  return (
    <>
      <title>Services | Admin</title>
      <PageHeader title="Services">
        {canChange && <Button onClick={() => setShowCategories(true)}>Categories</Button>}
        {canChange && (
          <Button look="main" icon={<Plus aria-hidden />} onClick={() => setEditing("new")}>
            Add service
          </Button>
        )}
      </PageHeader>
      <div className="filters">
        <SearchBox label="Name" value={search} onChange={(value) => setFilters({ search: value })} />
      </div>
      <ErrorNote error={setActive.error} />
      <Loaded query={services}>
        {({ items, total }) =>
          items.length === 0 ? (
            <Empty
              icon={<Wrench aria-hidden />}
              title={search ? "No service matches" : "No services yet"}
            >
              {search
                ? "Try a part of the name."
                : "Add what customers can book, with a price and how long it takes."}
            </Empty>
          ) : (
            <>
              {byCategory(items).map(({ category, services: group }) => {
                const hidden = categories.data?.items.some(
                  (item) => item.id === category.id && !item.is_active,
                );
                return (
                  <section key={category.id} className="group">
                    <div className="group-head">
                      <h2>{category.name}</h2>
                      <span className="muted">{count(group.length, "service")}</span>
                      {hidden && (
                        <span className="muted">
                          Hidden from customers, because the category is inactive
                        </span>
                      )}
                    </div>
                    <ul className="service-list">
                      {group.map((service) => (
                        <li key={service.id} className={service.is_active ? "" : "is-off"}>
                          <div className="service-text">
                            {canChange ? (
                              <button
                                type="button"
                                className="row-button"
                                onClick={() => setEditing(service)}
                              >
                                {service.name}
                              </button>
                            ) : (
                              <strong>{service.name}</strong>
                            )}
                            <p className="long-text">{service.description}</p>
                          </div>
                          <span className="service-facts">
                            <strong>{money(service.price, currency)}</strong>
                            <span>{durationLabel(service.duration_minutes)}</span>
                          </span>
                          {canChange ? (
                            <Switch
                              label={`Customers can book ${service.name}`}
                              hideLabel
                              checked={service.is_active}
                              disabled={setActive.isPending}
                              onChange={(is_active) =>
                                setActive.mutate({ id: service.id, is_active })
                              }
                            />
                          ) : (
                            <ActiveTag active={service.is_active} />
                          )}
                        </li>
                      ))}
                    </ul>
                  </section>
                );
              })}
              <Pager total={total} page={page} size={SIZE} onChange={setPage} />
            </>
          )
        }
      </Loaded>
      {editing && (
        <ServiceForm
          service={editing === "new" ? undefined : editing}
          categories={categories.data?.items ?? []}
          onClose={() => setEditing(null)}
          onAddCategory={() => {
            setEditing(null);
            setShowCategories(true);
          }}
        />
      )}
      {showCategories && <Categories onClose={() => setShowCategories(false)} />}
    </>
  );
}

function byCategory(services: Service[]) {
  const groups = new Map<number, { category: Service["category"]; services: Service[] }>();
  for (const service of services) {
    const group = groups.get(service.category.id) ?? { category: service.category, services: [] };
    group.services.push(service);
    groups.set(service.category.id, group);
  }
  return [...groups.values()].sort((a, b) => a.category.name.localeCompare(b.category.name));
}

function ServiceForm({
  service,
  categories,
  onClose,
  onAddCategory,
}: {
  service?: Service;
  categories: Category[];
  onClose: () => void;
  onAddCategory: () => void;
}) {
  const { currency } = useSettings();
  const [form, setForm] = useState({
    name: service?.name ?? "",
    description: service?.description ?? "",
    category_id: String(service?.category.id ?? categories.find((c) => c.is_active)?.id ?? ""),
    price: service?.price ?? "",
    duration_minutes: String(service?.duration_minutes ?? 60),
  });
  const save = useSave(
    () => {
      const body = { ...form, category_id: form.category_id || undefined };
      return service
        ? api<Service>("PATCH", `/admin/services/${service.id}`, { body })
        : api<Service>("POST", "/admin/services", { body });
    },
    (saved) => {
      toast(service ? "Changes saved." : `${saved.name} added. Choose who does it in Providers.`);
      onClose();
    },
  );
  const checks = useChecks(
    {
      name: text(2, 100)(form.name),
      category_id: form.category_id ? undefined : "Choose a category.",
      price: price(form.price),
      duration_minutes: whole(1, 1440)(form.duration_minutes),
      description: text(1, 2000)(form.description),
    },
    save.error,
  );
  const set =
    (name: keyof typeof form, allowed = (typed: string) => typed) =>
    (event: { target: { value: string } }) =>
      setForm({ ...form, [name]: allowed(event.target.value) });

  return (
    <Dialog
      title={service ? "Edit service" : "Add service"}
      onClose={onClose}
      footer={
        <>
          <Button onClick={onClose}>Close without saving</Button>
          <Button look="main" type="submit" form="service" busy={save.isPending}>
            {service ? "Save changes" : "Add service"}
          </Button>
        </>
      }
    >
      <Form
        id="service"
        className="form form-grid"
        onSubmit={() => checks.pass() && save.mutate(undefined)}
        error={save.error}
      >
        <Field label="Name" {...checks.at("name")} wide>
          {(props) => <input {...props} type="text" value={form.name} onChange={set("name")} />}
        </Field>
        <Field
          label="Category"
          {...checks.at("category_id")}
          hint={
            categories.length === 0 && (
              <button type="button" className="text-button" onClick={onAddCategory}>
                Add a category first
              </button>
            )
          }
          wide
        >
          {(props) => (
            <select {...props} value={form.category_id} onChange={set("category_id")}>
              {categories.length === 0 && <option value="">No categories yet</option>}
              {categories.map((category) => (
                <option key={category.id} value={category.id}>
                  {category.name}
                  {category.is_active ? "" : " (inactive)"}
                </option>
              ))}
            </select>
          )}
        </Field>
        <Field label={`Price (${currency})`} {...checks.at("price")}>
          {(props) => (
            <input
              {...props}
              type="text"
              inputMode="decimal"
              value={form.price}
              onChange={set("price", onlyAmount)}
            />
          )}
        </Field>
        <Field
          label="Takes how many minutes?"
          {...checks.at("duration_minutes")}
          hint={
            Number(form.duration_minutes) >= 60 && durationLabel(Number(form.duration_minutes))
          }
        >
          {(props) => (
            <input
              {...props}
              type="text"
              inputMode="numeric"
              value={form.duration_minutes}
              onChange={set("duration_minutes", onlyDigits)}
            />
          )}
        </Field>
        <Field
          label="Description"
          {...checks.at("description")}
          hint="Customers read this before they book."
          wide
        >
          {(props) => (
            <textarea
              {...props}
              rows={3}
              maxLength={2000}
              value={form.description}
              onChange={set("description")}
            />
          )}
        </Field>
        {service && (
          <p className="field-note field-wide">
            A new price or duration counts for new bookings only.
          </p>
        )}
      </Form>
    </Dialog>
  );
}

function Categories({ onClose }: { onClose: () => void }) {
  const [name, setName] = useState("");
  const categories = useGet<Page<Category>>("/admin/categories", { limit: 100 });
  const add = useSave(
    () => api<Category>("POST", "/admin/categories", { body: { name } }),
    (category) => {
      setName("");
      toast(`${category.name} added.`);
    },
  );
  const added = useChecks({ name: text(2, 50)(name) }, add.error);
  return (
    <Dialog title="Categories" onClose={onClose} footer={<Button onClick={onClose}>Done</Button>}>
      <Form
        className="form inline-form"
        onSubmit={() => added.pass() && add.mutate(undefined)}
        error={add.error}
      >
        <Field label="New category" {...added.at("name")}>
          {(props) => (
            <input
              {...props}
              type="text"
              value={name}
              onChange={(event) => setName(event.target.value)}
            />
          )}
        </Field>
        <Button type="submit" busy={add.isPending} disabled={!name.trim()}>
          Add
        </Button>
      </Form>
      <Loaded query={categories} rows={3}>
        {({ items }) => (
          <ul className="plain-list">
            {items.map((category) => (
              <CategoryRow key={category.id} category={category} />
            ))}
          </ul>
        )}
      </Loaded>
      <p className="field-note">
        Switching a category off hides all of its services from customers.
      </p>
    </Dialog>
  );
}

function CategoryRow({ category }: { category: Category }) {
  const [name, setName] = useState<string | null>(null);
  const save = useSave(
    (body: { name?: string; is_active?: boolean }) =>
      api<Category>("PATCH", `/admin/categories/${category.id}`, { body }),
    () => {
      setName(null);
      toast("Category saved.");
    },
  );
  const checks = useChecks({ name: text(2, 50)(name ?? "") }, save.error);
  return (
    <li>
      {name === null ? (
        <>
          <button
            type="button"
            className="row-button"
            title="Rename"
            onClick={() => setName(category.name)}
          >
            {category.name}
          </button>
          <Switch
            label={`${category.name} is active`}
            hideLabel
            checked={category.is_active}
            disabled={save.isPending}
            onChange={(is_active) => save.mutate({ is_active })}
          />
        </>
      ) : (
        <Form
          className="form inline-form"
          onSubmit={() => checks.pass() && save.mutate({ name })}
          error={save.error}
        >
          <Field label={`New name for ${category.name}`} {...checks.at("name")}>
            {(props) => (
              <input
                {...props}
                type="text"
                autoFocus
                value={name}
                onChange={(event) => setName(event.target.value)}
              />
            )}
          </Field>
          <Button type="submit" busy={save.isPending}>
            Rename
          </Button>
          <Button
            look="quiet"
            onClick={() => {
              save.reset();
              setName(null);
            }}
          >
            Undo
          </Button>
        </Form>
      )}
    </li>
  );
}
