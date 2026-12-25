import { X } from "lucide-react";
import { type ReactNode, useEffect, useId, useRef } from "react";

type Props = {
  title: ReactNode;
  onClose: () => void;
  children: ReactNode;
  /** A panel at the side for reading and quick actions, or a window for forms. */
  kind?: "panel" | "window";
  size?: "small" | "medium" | "large";
  /** Replaces the plain title bar. It must show the title itself. */
  header?: ReactNode;
  footer?: ReactNode;
};

/**
 * Built on the browser's own <dialog>: it keeps the keyboard inside, closes with Escape, and
 * returns the focus to where it was.
 */
export function Dialog({
  title,
  onClose,
  children,
  kind = "window",
  size = "medium",
  header,
  footer,
}: Props) {
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();

  useEffect(() => {
    const dialog = ref.current;
    dialog?.showModal();
    // Someone who opens a form wants to type, not to close it.
    dialog
      ?.querySelector<HTMLElement>(
        ".form > .field:first-child :is(input:not([type=date]), textarea)",
      )
      ?.focus();
    return () => dialog?.close();
  }, []);

  return (
    <dialog
      ref={ref}
      className={`dialog dialog-${kind} dialog-${size}`}
      aria-labelledby={titleId}
      onCancel={(event) => {
        if (event.target !== event.currentTarget) return;
        event.preventDefault();
        onClose();
      }}
      onMouseDown={(event) => {
        // A click next to a panel closes it. Windows contain forms, so there it would lose work.
        if (kind === "panel" && event.target === event.currentTarget) onClose();
      }}
    >
      <div className="dialog-box">
        <div className={header ? "dialog-top dialog-top-custom" : "dialog-top"}>
          {header ? (
            <div id={titleId} className="dialog-custom-title">
              {header}
            </div>
          ) : (
            <h2 id={titleId}>{title}</h2>
          )}
          <button type="button" className="icon-button dialog-close" onClick={onClose}>
            <X aria-hidden />
            <span className="visually-hidden">Close</span>
          </button>
        </div>
        <div className="dialog-body">{children}</div>
        {footer && <div className="dialog-footer">{footer}</div>}
      </div>
    </dialog>
  );
}
