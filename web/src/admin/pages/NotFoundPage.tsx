import { Compass, Lock, TriangleAlert } from "lucide-react";
import { Link, useRouteError } from "react-router";
import { Button, Empty } from "../../ui/parts";

export function NotFoundPage() {
  return (
    <Empty
      icon={<Compass aria-hidden />}
      title="This page does not exist"
      action={
        <Link className="button button-main" to="/">
          Go to the start page
        </Link>
      }
    >
      The address may be old or mistyped.
    </Empty>
  );
}

export function NoAccessPage() {
  return (
    <Empty
      icon={<Lock aria-hidden />}
      title="Your role does not include this page"
      action={
        <Link className="button button-main" to="/">
          Go to the start page
        </Link>
      }
    >
      If you need it for your work, ask an admin to change your role.
    </Empty>
  );
}

/** Shown instead of a blank page when a screen breaks. */
export function ScreenError() {
  console.error(useRouteError());
  return (
    <Empty
      icon={<TriangleAlert aria-hidden />}
      title="This screen stopped working"
      action={
        <Button look="main" onClick={() => window.location.reload()}>
          Load it again
        </Button>
      }
    >
      Your saved data is safe.
    </Empty>
  );
}
