import {
  CalendarDays,
  ClipboardList,
  HardHat,
  type LucideIcon,
  Mail,
  Settings,
  ShieldCheck,
  Users,
  Wrench,
} from "lucide-react";
import { allows } from "../api/access";
import type { Admin, Area } from "../api/types";

/** "team" is not an area: people and roles need full access. Without `needs`, it is for all. */
type Screen = { to: string; label: string; icon: LucideIcon; needs?: Area | "team" };

/** The main menu. */
const SCREENS: Screen[] = [
  { to: "/", label: "Today", icon: CalendarDays, needs: "bookings" },
  { to: "/bookings", label: "Bookings", icon: ClipboardList, needs: "bookings" },
  { to: "/customers", label: "Customers", icon: Users, needs: "customers" },
  { to: "/providers", label: "Providers", icon: HardHat, needs: "providers" },
  { to: "/services", label: "Services", icon: Wrench, needs: "services" },
  { to: "/emails", label: "Emails", icon: Mail, needs: "emails" },
  { to: "/team", label: "Team", icon: ShieldCheck, needs: "team" },
  { to: "/settings", label: "Settings", icon: Settings },
];

export function mayOpen(me: Admin, needs: Screen["needs"]): boolean {
  if (!needs) return true;
  return needs === "team" ? me.role.full_access : allows(me, needs);
}

export const screensFor = (me: Admin) => SCREENS.filter(({ needs }) => mayOpen(me, needs));
