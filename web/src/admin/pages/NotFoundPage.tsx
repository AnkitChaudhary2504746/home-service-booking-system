import { Compass, TriangleAlert } from "lucide-react";
import { Link, useRouteError } from "react-router";
import { Button, Empty } from "../../ui/parts";

export function NotFoundPage() {
  return (
    <Empty
      icon={<Compass aria-hidden />}
      title="This page does not exist"
      action={
        <Link className="button button-main" to="/">
          Go to today
        </Link>
      }
    >
      The address may be old or mistyped.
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
