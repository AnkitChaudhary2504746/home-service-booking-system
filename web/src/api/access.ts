/** What the role of the person who is logged in allows. The server checks it again every time. */
import { useGet } from "./hooks";
import type { Access, Admin, Area } from "./types";

/** Loaded before any screen is shown, so screens can rely on it. */
export function useMe(): Admin {
  const { data } = useGet<Admin>("/admin/me");
  if (!data) throw new Error("The account is used before it is loaded");
  return data;
}

export function allows({ role }: Admin, area: Area, needed: Access = "view"): boolean {
  const granted = role.permissions[area];
  return role.full_access || granted === "manage" || granted === needed;
}

/** `can("bookings")` asks about seeing, `can("bookings", "manage")` about changing. */
export function useCan() {
  const me = useMe();
  return (area: Area, needed?: Access) => allows(me, area, needed);
}
