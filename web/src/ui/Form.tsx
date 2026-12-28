import { type ReactNode, useEffect, useId, useRef } from "react";
import { ApiError, messageOf } from "../api/errors";

type FormProps = {
  /** Returning false means: something is wrong, and nothing was sent. */
  onSubmit: () => unknown;
  error?: unknown;
  children: ReactNode;
  id?: string;
  className?: string;
};

/** Problems are shown at the right field, whether they were found here or by the server. */
export function Form({ onSubmit, error, children, id, className = "form" }: FormProps) {
  const ref = useRef<HTMLFormElement>(null);

  const focusProblem = () =>
    ref.current?.querySelector<HTMLElement>("[aria-invalid=true]")?.focus();
  useEffect(() => {
    if (error) focusProblem();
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
        // After the problems are shown, go to the first one.
        if (onSubmit() === false) setTimeout(focusProblem);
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
  /** Called when somebody leaves the field after typing something. */
  onLeave?: () => void;
  children: (props: ControlProps) => ReactNode;
};

export function Field({ label, hint, error, optional, wide, onLeave, children }: FieldProps) {
  const id = useId();
  const noteId = `${id}-note`;
  const note = error ?? hint;
  return (
    <div
      className={wide ? "field field-wide" : "field"}
      onBlur={({ target }) => {
        // Only a moment later: a new message moves the button that is being clicked right now.
        if ((target as HTMLInputElement).value) setTimeout(() => onLeave?.(), 150);
      }}
    >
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
