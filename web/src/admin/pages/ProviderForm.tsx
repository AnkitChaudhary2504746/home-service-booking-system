import { X } from "lucide-react";
import { useState } from "react";
import { useCan } from "../../api/access";
import { api } from "../../api/client";
import { useGet, useSave, useSettings } from "../../api/hooks";
import type { JobHandover, Page, Provider, Service } from "../../api/types";
import { email, fullMobile, mobile, onlyEmail, onlyName, personName } from "../../lib/checks";
import { count } from "../../lib/format";
import { Dialog } from "../../ui/Dialog";
import { Field, fieldError, Form } from "../../ui/Form";
import { MobileInput } from "../../ui/MobileInput";
import { Button, Loaded } from "../../ui/parts";
import { toast } from "../../ui/Toasts";
import { useChecks } from "../../ui/useChecks";
import { HandoverDialog, resultOf, useHandover } from "../booking/handover";

type Props = { provider?: Provider; onClose: () => void; onSaved: (provider: Provider) => void };

export function ProviderForm({ provider, onClose, onSaved }: Props) {
  const settings = useSettings();
  const [form, setForm] = useState({
    name: provider?.name ?? "",
    mobile_number: fullMobile(provider?.mobile_number ?? "", settings),
    email: provider?.email ?? "",
    skills: provider?.skills ?? [],
    service_ids: provider?.services.map((service) => service.id) ?? [],
  });
  const [skill, setSkill] = useState("");
  const canSeeServices = useCan()("services");
  const services = useGet<Page<Service>>("/admin/services", { limit: 100 }, {
    enabled: canSeeServices,
  });
  const save = useSave(
    (_: JobHandover[]) => {
      const skills = withSkill(form.skills, skill); // Typed, but not added with Enter yet.
      const body = { ...form, skills };
      return provider
        ? api<Provider>("PATCH", `/admin/providers/${provider.id}`, { body })
        : api<Provider>("POST", "/admin/providers", { body });
    },
    (saved, handedOver) => {
      toast(
        provider
          ? `Changes saved. ${resultOf(handedOver)}`.trim()
          : `${saved.name} added. Now set the working hours.`,
      );
      onSaved(saved);
    },
  );
  // Only a service that is taken away can leave jobs behind.
  const { jobs, check, goBack } = useHandover(
    () =>
      provider
        ? api<JobHandover[]>("POST", `/admin/providers/${provider.id}/preview`, {
            body: { service_ids: form.service_ids },
          })
        : Promise.resolve([]),
    save,
  );
  const checks = useChecks(
    {
      name: personName(form.name),
      mobile_number: mobile(settings)(form.mobile_number),
      email: email(form.email),
    },
    save.error,
  );

  if (jobs.length > 0) {
    return (
      <HandoverDialog
        title={`${count(jobs.length, "job")} for services they no longer do`}
        jobs={jobs}
        confirm="Save changes"
        busy={save.isPending}
        error={save.error}
        onConfirm={() => save.mutate(jobs)}
        onBack={goBack}
      />
    );
  }

  return (
    <Dialog
      title={provider ? "Edit provider" : "Add provider"}
      onClose={onClose}
      footer={
        <>
          <Button onClick={onClose}>Close without saving</Button>
          <Button look="main" type="submit" form="provider" busy={check.isPending || save.isPending}>
            {provider ? "Save changes" : "Add provider"}
          </Button>
        </>
      }
    >
      <Form
        id="provider"
        className="form form-grid"
        onSubmit={() => checks.pass() && check.mutate()}
        error={check.error ?? save.error}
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
        <Field label="Email" {...checks.at("email")} wide>
          {(props) => (
            <input
              {...props}
              type="email"
              value={form.email}
              onChange={(event) => setForm({ ...form, email: onlyEmail(event.target.value) })}
            />
          )}
        </Field>
        {canSeeServices && (
          <fieldset className="field field-wide">
            <legend>Services they do</legend>
            <Loaded query={services} rows={1}>
              {({ items }) =>
                items.length === 0 ? (
                  <p className="field-note">Add services first, then choose them here.</p>
                ) : (
                  <div className="check-chips">
                    {items.map((service) => (
                      <label key={service.id}>
                        <input
                          type="checkbox"
                          checked={form.service_ids.includes(service.id)}
                          onChange={(event) =>
                            setForm({
                              ...form,
                              service_ids: event.target.checked
                                ? [...form.service_ids, service.id]
                                : form.service_ids.filter((id) => id !== service.id),
                            })
                          }
                        />
                        {service.name}
                        {!service.is_active && " (inactive)"}
                      </label>
                    ))}
                  </div>
                )
              }
            </Loaded>
          </fieldset>
        )}
        <Field
          label="Skills"
          optional
          hint="Press Enter after each one. Only your team sees them."
          error={fieldError(save.error, "skills")}
          wide
        >
          {(props) => (
            <div className="chip-input">
              {form.skills.map((item) => (
                <span key={item} className="chip">
                  {item}
                  <button
                    type="button"
                    onClick={() =>
                      setForm({ ...form, skills: form.skills.filter((other) => other !== item) })
                    }
                  >
                    <X aria-hidden />
                    <span className="visually-hidden">Remove {item}</span>
                  </button>
                </span>
              ))}
              <input
                {...props}
                type="text"
                maxLength={50}
                value={skill}
                onChange={(event) => setSkill(event.target.value)}
                onKeyDown={(event) => {
                  if ((event.key === "Enter" || event.key === ",") && skill.trim()) {
                    event.preventDefault();
                    setForm({ ...form, skills: withSkill(form.skills, skill) });
                    setSkill("");
                  }
                }}
              />
            </div>
          )}
        </Field>
      </Form>
    </Dialog>
  );
}

function withSkill(skills: string[], typed: string): string[] {
  const skill = typed.trim();
  const known = skills.some((item) => item.toLowerCase() === skill.toLowerCase());
  return !skill || known ? skills : [...skills, skill];
}
