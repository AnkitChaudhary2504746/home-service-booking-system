import { describe, expect, it } from "vitest";
import type { Access, Admin, Area } from "../api/types";
import { summaryOf } from "./pages/RoleForm";
import { screensFor } from "./screens";

function admin(access: Partial<Record<Area, Access>>, full_access = false): Admin {
  const none = { bookings: "none", customers: "none", providers: "none" } as const;
  const permissions = { ...none, services: "none", emails: "none", settings: "none", ...access };
  return {
    id: 1,
    name: "Test Person",
    email: "person@example.com",
    role: { id: 1, name: "Test", full_access, permissions: permissions as Record<Area, Access> },
    is_active: true,
    created_at: "2026-12-25T10:00:00+05:30",
    updated_at: "2026-12-25T10:00:00+05:30",
  };
}
const menu = (person: Admin) => screensFor(person).map(({ label }) => label);

describe("the menu", () => {
  it("shows everything to full access", () => {
    expect(menu(admin({}, true))).toHaveLength(8);
  });

  it("shows only what the role may see", () => {
    expect(menu(admin({ bookings: "view", emails: "manage" }))).toEqual([
      "Today",
      "Bookings",
      "Emails",
      "Settings",
    ]);
  });

  it("never shows the team page without full access", () => {
    const all = { bookings: "manage", customers: "manage", settings: "manage" } as const;
    expect(menu(admin(all))).not.toContain("Team");
  });
});

describe("the summary of a role", () => {
  it("says what the role does in words", () => {
    const { role } = admin({ bookings: "manage", customers: "manage", services: "view" });
    const now = { created_at: "", updated_at: "" };
    expect(summaryOf({ ...role, ...now })).toBe("Manages bookings and customers. Sees services.");
    expect(summaryOf({ ...admin({}).role, ...now })).toBe("Can only log in.");
  });
});
