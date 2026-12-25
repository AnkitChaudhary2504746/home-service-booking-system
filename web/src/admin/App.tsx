import { useQueryClient } from "@tanstack/react-query";
import { type ReactNode, useEffect, useSyncExternalStore } from "react";
import { createBrowserRouter, Navigate } from "react-router";
import { RouterProvider } from "react-router/dom";
import { useMe } from "../api/access";
import { session } from "../api/session";
import type { Area } from "../api/types";
import { Layout } from "./Layout";
import { Login } from "./Login";
import { BookingsPage } from "./pages/BookingsPage";
import { CustomersPage } from "./pages/CustomersPage";
import { EmailsPage } from "./pages/EmailsPage";
import { NoAccessPage, NotFoundPage, ScreenError } from "./pages/NotFoundPage";
import { ProviderPage } from "./pages/ProviderPage";
import { ProvidersPage } from "./pages/ProvidersPage";
import { ServicesPage } from "./pages/ServicesPage";
import { SettingsPage } from "./pages/SettingsPage";
import { TeamPage } from "./pages/TeamPage";
import { TodayPage } from "./pages/TodayPage";
import { WordingPage } from "./pages/WordingPage";
import { mayOpen, screensFor } from "./screens";

/** Keeps a screen closed for roles that may not see it, however they got to its address. */
function Only({ needs, children }: { needs: Area | "team"; children: ReactNode }) {
  return mayOpen(useMe(), needs) ? children : <NoAccessPage />;
}

/** The first screen after the login. Roles without bookings start at their own first screen. */
function Start() {
  const me = useMe();
  if (mayOpen(me, "bookings")) return <TodayPage />;
  return <Navigate to={screensFor(me)[0]?.to ?? "/settings"} replace />;
}

const only = (needs: Area | "team", screen: ReactNode) => <Only needs={needs}>{screen}</Only>;

const router = createBrowserRouter(
  [
    {
      element: <Layout />,
      errorElement: <ScreenError />,
      children: [
        {
          errorElement: <ScreenError />,
          children: [
            { index: true, element: <Start /> },
            { path: "bookings", element: only("bookings", <BookingsPage />) },
            { path: "customers", element: only("customers", <CustomersPage />) },
            { path: "providers", element: only("providers", <ProvidersPage />) },
            { path: "providers/:id", element: only("providers", <ProviderPage />) },
            { path: "services", element: only("services", <ServicesPage />) },
            { path: "emails", element: only("emails", <EmailsPage />) },
            { path: "emails/wording", element: <Navigate to="booking_created" replace /> },
            { path: "emails/wording/:kind", element: only("emails", <WordingPage />) },
            { path: "team", element: only("team", <TeamPage />) },
            { path: "settings", element: <SettingsPage /> },
            { path: "*", element: <NotFoundPage /> },
          ],
        },
      ],
    },
  ],
  { basename: "/admin" },
);

export function App() {
  const token = useSyncExternalStore(session.subscribe, session.token);
  const queries = useQueryClient();

  // Nothing that one admin loaded may be left for the next person at this computer.
  useEffect(() => {
    if (!token) queries.clear();
  }, [token, queries]);

  return token ? <RouterProvider router={router} /> : <Login />;
}
