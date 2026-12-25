import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useSyncExternalStore } from "react";
import { createBrowserRouter, Navigate } from "react-router";
import { RouterProvider } from "react-router/dom";
import { session } from "../api/session";
import { Layout } from "./Layout";
import { Login } from "./Login";
import { BookingsPage } from "./pages/BookingsPage";
import { CustomersPage } from "./pages/CustomersPage";
import { EmailsPage } from "./pages/EmailsPage";
import { NotFoundPage, ScreenError } from "./pages/NotFoundPage";
import { ProviderPage } from "./pages/ProviderPage";
import { ProvidersPage } from "./pages/ProvidersPage";
import { ServicesPage } from "./pages/ServicesPage";
import { SettingsPage } from "./pages/SettingsPage";
import { TodayPage } from "./pages/TodayPage";
import { WordingPage } from "./pages/WordingPage";

const router = createBrowserRouter(
  [
    {
      element: <Layout />,
      errorElement: <ScreenError />,
      children: [
        {
          errorElement: <ScreenError />,
          children: [
            { index: true, element: <TodayPage /> },
            { path: "bookings", element: <BookingsPage /> },
            { path: "customers", element: <CustomersPage /> },
            { path: "providers", element: <ProvidersPage /> },
            { path: "providers/:id", element: <ProviderPage /> },
            { path: "services", element: <ServicesPage /> },
            { path: "emails", element: <EmailsPage /> },
            { path: "emails/wording", element: <Navigate to="booking_created" replace /> },
            { path: "emails/wording/:kind", element: <WordingPage /> },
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
