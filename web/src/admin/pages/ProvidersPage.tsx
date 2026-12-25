import { HardHat, Plus } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate } from "react-router";
import { useCan } from "../../api/access";
import { useGet } from "../../api/hooks";
import type { Page, Provider, Service } from "../../api/types";
import {
  ActiveTag,
  Avatar,
  Button,
  Choices,
  Empty,
  Loaded,
  PAGE_SIZE,
  PageHeader,
  Pager,
  SearchBox,
} from "../../ui/parts";
import { useFilters } from "../panels";
import { ProviderForm } from "./ProviderForm";

export function ProvidersPage() {
  const { get, setFilters, page, setPage } = useFilters();
  const [adding, setAdding] = useState(false);
  const navigate = useNavigate();
  const can = useCan();
  const active = get("active");
  const providers = useGet<Page<Provider>>(
    "/admin/providers",
    {
      search: get("search"),
      service_id: get("service"),
      is_active: active === "no" ? false : active === "all" ? null : true,
      limit: PAGE_SIZE,
      offset: page * PAGE_SIZE,
    },
    { keepPrevious: true },
  );
  const services = useGet<Page<Service>>("/admin/services", { limit: 100 }, {
    enabled: can("services"),
  });
  const filtered = Boolean(get("search") || get("service") || active);

  return (
    <>
      <title>Providers | Admin</title>
      <PageHeader title="Providers">
        {can("providers", "manage") && (
          <Button look="main" icon={<Plus aria-hidden />} onClick={() => setAdding(true)}>
            Add provider
          </Button>
        )}
      </PageHeader>
      <div className="filters">
        <SearchBox
          label="Name"
          value={get("search")}
          onChange={(search) => setFilters({ search })}
        />
        <Choices
          label="Active or inactive"
          options={[
            { value: "", label: "Active" },
            { value: "no", label: "Inactive" },
            { value: "all", label: "All" },
          ]}
          value={active}
          onChange={(value) => setFilters({ active: value })}
        />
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
      </div>
      <Loaded query={providers}>
        {({ items, total }) =>
          items.length === 0 ? (
            <Empty
              icon={<HardHat aria-hidden />}
              title={filtered ? "Nobody matches" : "No providers yet"}
            >
              {filtered
                ? "Try another service, or look at all providers."
                : "Add the people who do the jobs, then set when they work."}
            </Empty>
          ) : (
            <>
              <ul className="cards">
                {items.map((provider) => (
                  <li key={provider.id} className="card card-link">
                    <div className="with-avatar">
                      <Avatar name={provider.name} />
                      <div>
                        <h2>
                          <Link to={`/providers/${provider.id}`}>{provider.name}</Link>
                        </h2>
                        <p className="muted">{provider.mobile_number}</p>
                      </div>
                      {!provider.is_active && <ActiveTag active={false} />}
                    </div>
                    <p>
                      {provider.services.length > 0
                        ? provider.services.map((service) => service.name).join(", ")
                        : "No services yet"}
                    </p>
                  </li>
                ))}
              </ul>
              <Pager total={total} page={page} onChange={setPage} />
            </>
          )
        }
      </Loaded>
      {adding && (
        <ProviderForm
          onClose={() => setAdding(false)}
          onSaved={(provider) => void navigate(`/providers/${provider.id}`)}
        />
      )}
    </>
  );
}
