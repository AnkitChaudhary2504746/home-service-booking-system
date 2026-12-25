import { LogOut, Menu, Search } from "lucide-react";
import { useEffect, useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router";
import { useGet } from "../api/hooks";
import { session } from "../api/session";
import type { Admin, BusinessSettings } from "../api/types";
import { Dialog } from "../ui/Dialog";
import { Avatar, Loaded } from "../ui/parts";
import { BookingPanel } from "./booking/BookingPanel";
import { NewBooking } from "./booking/NewBooking";
import { Logo } from "./Logo";
import { usePanel } from "./panels";
import { QuickSearch } from "./QuickSearch";
import { SCREENS } from "./screens";

const isMac = navigator.platform.startsWith("Mac");

export function Layout() {
  const settings = useGet<BusinessSettings>("/admin/settings");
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
        {/* Every screen needs the time zone and currency, so they are loaded first. */}
        <Loaded query={settings}>{() => <Outlet />}</Loaded>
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
      {settings.data && searching && <QuickSearch onClose={() => setSearching(false)} />}
      {settings.data && bookingId && (
        <BookingPanel key={bookingId} reference={bookingId} onClose={() => setBookingId(null)} />
      )}
      {settings.data && creating && (
        <NewBooking
          onClose={() => setCreating(null)}
          onCreated={(reference) => setBookingId(reference, ["new"])}
        />
      )}
    </div>
  );
}

function Navigation({ company, onSearch }: { company: string; onSearch: () => void }) {
  const me = useGet<Admin>("/admin/me");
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
        {SCREENS.map(({ to, label, icon: Icon }) => (
          <NavLink key={to} to={to} end={to === "/"}>
            <Icon aria-hidden />
            {label}
          </NavLink>
        ))}
      </nav>
      <div className="me">
        {me.data && (
          <>
            <Avatar name={me.data.name} />
            <span className="me-name">
              {me.data.name}
              <small>{me.data.email}</small>
            </span>
          </>
        )}
        <button type="button" className="icon-button" onClick={session.logOut} title="Log out">
          <LogOut aria-hidden />
          <span className="visually-hidden">Log out</span>
        </button>
      </div>
    </>
  );
}
