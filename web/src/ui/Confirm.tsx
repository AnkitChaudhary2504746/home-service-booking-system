import type { ReactNode } from "react";
import { useBlocker } from "react-router";
import { useEffect } from "react";
import { Dialog } from "./Dialog";
import { ErrorNote } from "./Form";
import { Button } from "./parts";

type Props = {
  title: string;
  children: ReactNode;
  confirm: string;
  cancel?: string;
  busy?: boolean;
  error?: unknown;
  onConfirm: () => void;
  onClose: () => void;
};

export function Confirm({
  title,
  children,
  confirm,
  cancel = "Go back",
  busy,
  error,
  onConfirm,
  onClose,
}: Props) {
  return (
    <Dialog
      title={title}
      size="small"
      onClose={onClose}
      footer={
        <>
          <Button onClick={onClose}>{cancel}</Button>
          <Button look="danger" busy={busy} onClick={onConfirm}>
            {confirm}
          </Button>
        </>
      }
    >
      {children}
      <ErrorNote error={error} />
    </Dialog>
  );
}

/** Asks before changes that are not saved yet get lost. */
export function UnsavedGuard({ when }: { when: boolean }) {
  const blocker = useBlocker(
    ({ currentLocation, nextLocation }) =>
      when && currentLocation.pathname !== nextLocation.pathname,
  );

  useEffect(() => {
    if (!when) return;
    const warn = (event: BeforeUnloadEvent) => event.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [when]);

  if (blocker.state !== "blocked") return null;
  return (
    <Confirm
      title="Leave without saving?"
      confirm="Leave without saving"
      cancel="Keep editing"
      onConfirm={() => blocker.proceed()}
      onClose={() => blocker.reset()}
    >
      <p>Your changes on this page are not saved yet.</p>
    </Confirm>
  );
}
