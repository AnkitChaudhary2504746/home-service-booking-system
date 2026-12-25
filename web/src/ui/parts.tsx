/** Small building blocks used by every screen. */
import { ChevronLeft, ChevronRight, LoaderCircle, Search, TriangleAlert } from "lucide-react";
import { type ButtonHTMLAttributes, type ReactNode, useEffect, useRef, useState } from "react";
import { messageOf } from "../api/errors";
import { initials } from "../lib/format";

type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  look?: "main" | "plain" | "quiet" | "danger";
  busy?: boolean;
  icon?: ReactNode;
};

export function Button({
  look = "plain",
  busy,
  icon,
  children,
  className = "",
  ...rest
}: ButtonProps) {
  return (
    <button
      type="button"
      {...rest}
      className={`button button-${look} ${className}`}
      disabled={busy || rest.disabled}
      aria-busy={busy || undefined}
    >
      {busy ? <LoaderCircle className="spin" aria-hidden /> : icon}
      {children}
    </button>
  );
}

export function PageHeader({
  title,
  intro,
  children,
}: {
  title: ReactNode;
  intro?: ReactNode;
  children?: ReactNode;
}) {
  return (
    <header className="page-header">
      <div>
        <h1>{title}</h1>
        {intro && <p className="page-intro">{intro}</p>}
      </div>
      {children && <div className="page-actions">{children}</div>}
    </header>
  );
}

export function Empty({
  icon,
  title,
  children,
  action,
}: {
  icon?: ReactNode;
  title: string;
  children?: ReactNode;
  action?: ReactNode;
}) {
  return (
    <div className="empty">
      {icon && <span className="empty-icon">{icon}</span>}
      <h2>{title}</h2>
      {children && <p>{children}</p>}
      {action}
    </div>
  );
}

type Loadable = { isPending: boolean; error: unknown; refetch: () => unknown };

/** Shows the waiting or error state of a request, and its content once it is there. */
export function Loaded<Data>({
  query,
  rows = 4,
  children,
}: {
  query: Loadable & { data: Data | undefined };
  rows?: number;
  children: (data: Data) => ReactNode;
}) {
  if (query.data !== undefined) return children(query.data);
  if (query.isPending) {
    return (
      <div className="skeleton" role="status" aria-label="Loading">
        {Array.from({ length: rows }, (_, index) => (
          <span key={index} />
        ))}
      </div>
    );
  }
  return (
    <Empty
      icon={<TriangleAlert aria-hidden />}
      title="This could not be loaded"
      action={<Button onClick={() => void query.refetch()}>Try again</Button>}
    >
      {messageOf(query.error)}
    </Empty>
  );
}

export function Avatar({ name }: { name: string }) {
  return (
    <span className="avatar" aria-hidden>
      {initials(name)}
    </span>
  );
}

export function Tag({ tone = "grey", children }: { tone?: string; children: ReactNode }) {
  return <span className={`tag tag-${tone}`}>{children}</span>;
}

export const ActiveTag = ({ active }: { active: boolean }) =>
  active ? <Tag tone="green">Active</Tag> : <Tag>Inactive</Tag>;

export type Option<Value extends string> = { value: Value; label: ReactNode };

/** A row of choices of which exactly one is on. */
export function Choices<Value extends string>({
  label,
  options,
  value,
  onChange,
}: {
  label: string;
  options: Option<Value>[];
  value: Value;
  onChange: (value: Value) => void;
}) {
  return (
    <div className="choices" role="group" aria-label={label}>
      {options.map((option) => (
        <button
          key={option.value}
          type="button"
          aria-pressed={option.value === value}
          onClick={() => onChange(option.value)}
        >
          {option.label}
        </button>
      ))}
    </div>
  );
}

/** Waits until the typing stops, so that not every letter starts a search. */
export function SearchBox({
  label,
  value,
  onChange,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
}) {
  const [text, setText] = useState(value);
  const latest = useRef(onChange);
  latest.current = onChange;

  useEffect(() => setText(value), [value]);
  useEffect(() => {
    if (text === value) return;
    const timer = setTimeout(() => latest.current(text), 250);
    return () => clearTimeout(timer);
  }, [text, value]);

  return (
    <div className="search">
      <Search aria-hidden />
      <input
        type="search"
        aria-label={label}
        placeholder={label}
        maxLength={100}
        value={text}
        onChange={(event) => setText(event.target.value)}
        // Searching inside a form must not send the form.
        onKeyDown={(event) => event.key === "Enter" && event.preventDefault()}
      />
    </div>
  );
}

export const PAGE_SIZE = 20;

export function Pager({
  total,
  page,
  onChange,
  size = PAGE_SIZE,
}: {
  total: number;
  /** Counted from 0. */
  page: number;
  onChange: (page: number) => void;
  size?: number;
}) {
  // Deleting or filtering can empty the last page: go back to one that exists.
  const last = Math.max(0, Math.ceil(total / size) - 1);
  useEffect(() => {
    if (page > last) onChange(last);
  }, [page, last, onChange]);

  if (total <= size) return null;
  return (
    <nav className="pager" aria-label="Pages">
      <span>
        {page * size + 1} to {Math.min(total, (page + 1) * size)} of {total}
      </span>
      <Button
        icon={<ChevronLeft aria-hidden />}
        disabled={page === 0}
        onClick={() => onChange(page - 1)}
      >
        Back
      </Button>
      <Button disabled={page >= last} onClick={() => onChange(page + 1)}>
        Next
        <ChevronRight aria-hidden />
      </Button>
    </nav>
  );
}
