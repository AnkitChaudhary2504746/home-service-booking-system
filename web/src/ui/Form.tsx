import { type ReactNode, useEffect, useId, useRef } from "react";
import { ApiError, messageOf } from "../api/errors";

type FormProps = {
  onSubmit: () => void;
  error?: unknown;
  children: ReactNode;
  id?: string;
  className?: string;
};

/** The server checks the values; its answer is shown at the right field. */
export function Form({ onSubmit, error, children, id, className = "form" }: FormProps) {
  const ref = useRef<HTMLFormElement>(null);

  useEffect(() => {
    if (error) ref.current?.querySelector<HTMLElement>("[aria-invalid=true]")?.focus();
  }, [error]);

  return (
    <form
      ref={ref}
      id={id}
      className={className}
      noValidate
      onSubmit={(event) => {
        event.preventDefault();
        event.stopPropagation(); // A form inside another window must not submit that one too.
        onSubmit();
      }}
    >
      {children}
      <ErrorNote error={error} />
    </form>
  );
}

export function ErrorNote({ error }: { error: unknown }) {
  if (!error) return null;
  return (
    <p className="note note-error" role="alert">
      {messageOf(error)}
    </p>
  );
}

export const fieldError = (error: unknown, name: string): string | undefined =>
  error instanceof ApiError ? error.fields[name] : undefined;

type ControlProps = {
  id: string;
  "aria-invalid": boolean | undefined;
  "aria-describedby": string | undefined;
};

type FieldProps = {
  label: ReactNode;
  hint?: ReactNode;
  error?: string;
  optional?: boolean;
  wide?: boolean;
  children: (props: ControlProps) => ReactNode;
};

export function Field({ label, hint, error, optional, wide, children }: FieldProps) {
  const id = useId();
  const noteId = `${id}-note`;
  const note = error ?? hint;
  return (
    <div className={wide ? "field field-wide" : "field"}>
      <label htmlFor={id}>
        {label}
        {optional && <span className="optional"> (optional)</span>}
      </label>
      {children({
        id,
        "aria-invalid": error ? true : undefined,
        "aria-describedby": note ? noteId : undefined,
      })}
      {note && (
        <p id={noteId} className={error ? "field-note field-error" : "field-note"}>
          {note}
        </p>
      )}
    </div>
  );
}

type SwitchProps = {
  checked: boolean;
  onChange: (checked: boolean) => void;
  label: ReactNode;
  hint?: ReactNode;
  hideLabel?: boolean;
  disabled?: boolean;
};

export function Switch({ checked, onChange, label, hint, hideLabel, disabled }: SwitchProps) {
  const hintId = useId();
  return (
    <label className="switch">
      <input
        type="checkbox"
        role="switch"
        checked={checked}
        disabled={disabled}
        aria-describedby={hint ? hintId : undefined}
        onChange={(event) => onChange(event.target.checked)}
      />
      <span className="switch-track" aria-hidden />
      <span className={hideLabel ? "visually-hidden" : "switch-text"}>
        {label}
        {hint && (
          <span id={hintId} className="field-note">
            {hint}
          </span>
        )}
      </span>
    </label>
  );
}
