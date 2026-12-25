import { LogOut, Menu, Search } from "lucide-react";
import { useEffect, useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router";
import { allows } from "../api/access";
import { logOut } from "../api/client";
import { useGet } from "../api/hooks";
import type { Admin, BusinessSettings } from "../api/types";
import { Dialog } from "../ui/Dialog";
import { Avatar, Loaded } from "../ui/parts";
import { BookingPanel } from "./booking/BookingPanel";
import { NewBooking } from "./booking/NewBooking";
import { Logo } from "./Logo";
import { usePanel } from "./panels";
import { QuickSearch } from "./QuickSearch";
import { screensFor } from "./screens";

const isMac = navigator.platform.startsWith("Mac");

export function Layout() {
  const settings = useGet<BusinessSettings>("/admin/settings");
  // Asked again every minute, so that a changed role also changes the menu.
  const me = useGet<Admin>("/admin/me", undefined, { refetchInterval: 60_000 });
  const ready = settings.data && me.data;
  const [menuOpen, setMenuOpen] = useState(false);
  const [searching, setSearching] = useState(false);
  const { pathname } = useLocation();
  const [bookingId, setBookingId] = usePanel("booking");
  const [creating, setCreating] = usePanel("new");

  useEffect(() => setMenuOpen(false), [pathname]);
  // The braces matter: scrollTo returns a promise in new browsers, and React would call it.
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [pathname]);
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setSearching(true);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const name = settings.data?.company_name ?? "";
  const navigation = (
    <Navigation
      company={name}
      me={me.data}
      onSearch={() => {
        setMenuOpen(false);
        setSearching(true);
      }}
    />
  );

  return (
    <div className="app">
      <a className="skip-link" href="#content">
        Skip to content
      </a>
      <aside className="sidebar">{navigation}</aside>
      <div className="topbar">
        <button type="button" className="icon-button" onClick={() => setMenuOpen(true)}>
          <Menu aria-hidden />
          <span className="visually-hidden">Menu</span>
        </button>
        <span className="topbar-name">{name}</span>
        <button type="button" className="icon-button" onClick={() => setSearching(true)}>
          <Search aria-hidden />
          <span className="visually-hidden">Search</span>
        </button>
      </div>
      <main id="content" className="content" tabIndex={-1}>
        {/* Every screen needs the time zone, the currency and the role, so they come first. */}
        <Loaded query={settings}>
          {() => <Loaded query={me}>{() => <Outlet />}</Loaded>}
        </Loaded>
      </main>

      {menuOpen && (
        <Dialog
          title="Menu"
          kind="panel"
          size="small"
          header={<span className="visually-hidden">Menu</span>}
          onClose={() => setMenuOpen(false)}
        >
          <div className="sidebar sidebar-open">{navigation}</div>
        </Dialog>
      )}
      {ready && searching && <QuickSearch onClose={() => setSearching(false)} />}
      {ready && bookingId && allows(ready, "bookings") && (
        <BookingPanel key={bookingId} reference={bookingId} onClose={() => setBookingId(null)} />
      )}
      {ready && creating && allows(ready, "bookings", "manage") && (
        <NewBooking
          onClose={() => setCreating(null)}
          onCreated={(reference) => setBookingId(reference, ["new"])}
        />
      )}
    </div>
  );
}

function Navigation({
  company,
  me,
  onSearch,
}: {
  company: string;
  me: Admin | undefined;
  onSearch: () => void;
}) {
  return (
    <>
      <div className="brand">
        <Logo />
        <span>{company}</span>
      </div>
      <button type="button" className="search-button" onClick={onSearch}>
        <Search aria-hidden />
        Find anything
        <kbd>{isMac ? "⌘K" : "Ctrl K"}</kbd>
      </button>
      <nav aria-label="Main">
        {me && screensFor(me).map(({ to, label, icon: Icon }) => (
          <NavLink key={to} to={to} end={to === "/"}>
            <Icon aria-hidden />
            {label}
          </NavLink>
        ))}
      </nav>
      <div className="me">
        {me && (
          <>
            <Avatar name={me.name} />
            <span className="me-name" title={me.email}>
              {me.name}
              <small>{me.role.name}</small>
            </span>
          </>
        )}
        <button type="button" className="icon-button" onClick={() => void logOut()} title="Log out">
          <LogOut aria-hidden />
          <span className="visually-hidden">Log out</span>
        </button>
      </div>
    </>
  );
}
