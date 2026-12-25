import {
  CalendarDays,
  ClipboardList,
  HardHat,
  Mail,
  Settings,
  Users,
  Wrench,
} from "lucide-react";

/** The main menu. */
export const SCREENS = [
  { to: "/", label: "Today", icon: CalendarDays },
  { to: "/bookings", label: "Bookings", icon: ClipboardList },
  { to: "/customers", label: "Customers", icon: Users },
  { to: "/providers", label: "Providers", icon: HardHat },
  { to: "/services", label: "Services", icon: Wrench },
  { to: "/emails", label: "Emails", icon: Mail },
  { to: "/settings", label: "Settings", icon: Settings },
];
