import { useState } from "react";
import { fieldError } from "./Form";

/**
 * Shows what is wrong as soon as somebody leaves a field, instead of only after saving.
 *
 * `problems` has the message for every field, or undefined. Usage:
 *
 *   const checks = useChecks({ name: personName(form.name) }, save.error);
 *   <Form onSubmit={() => checks.pass() && save.mutate()}>
 *     <Field label="Name" {...checks.at("name")}>
 */
export function useChecks<Name extends string>(
  problems: Record<Name, string | undefined>,
  serverError?: unknown,
) {
  const names = Object.keys(problems) as Name[];
  const [seen, setSeen] = useState<ReadonlySet<Name>>(new Set());
  return {
    at: (name: Name) => ({
      error: (seen.has(name) ? problems[name] : undefined) ?? fieldError(serverError, name),
      onLeave: () => setSeen((before) => new Set(before).add(name)),
    }),
    /** Call it before saving. From then on, all problems are shown. */
    pass: () => {
      setSeen(new Set(names));
      return names.every((name) => !problems[name]);
    },
  };
}
