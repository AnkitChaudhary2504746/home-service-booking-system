import { CircleAlert, CircleCheck } from "lucide-react";
import { useEffect, useRef, useSyncExternalStore } from "react";

type Toast = { id: number; text: string; bad: boolean };

let toasts: Toast[] = [];
let nextId = 1;
const listeners = new Set<() => void>();

function update(next: Toast[]) {
  toasts = next;
  for (const listener of listeners) listener();
}

/** A short message that disappears by itself. */
export function toast(text: string, { bad = false } = {}): void {
  const id = nextId++;
  update([...toasts.slice(-2), { id, text, bad }]);
  setTimeout(() => update(toasts.filter((item) => item.id !== id)), bad ? 8000 : 4500);
}

export function Toasts() {
  const items = useSyncExternalStore(
    (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    () => toasts,
  );
  const ref = useRef<HTMLDivElement>(null);
  const newest = items.at(-1)?.id;

  // Shown as a popover, and shown again for each message, to stay above open windows.
  useEffect(() => {
    const element = ref.current;
    if (!element) return;
    if (element.matches(":popover-open")) element.hidePopover();
    if (newest) element.showPopover();
  }, [newest]);

  return (
    <div ref={ref} popover="manual" className="toasts" role="status">
      {items.map((item) => (
        <p key={item.id} className={item.bad ? "toast toast-bad" : "toast"}>
          {item.bad ? <CircleAlert aria-hidden /> : <CircleCheck aria-hidden />}
          {item.text}
        </p>
      ))}
    </div>
  );
}
