/** The admin's login token. It survives a refresh and is gone when the tab is closed. */
import type { AdminToken } from "./types";

const KEY = "admin-session";
type Saved = { token: string; expiresAt: string };

let ended = false;
let current = read();
const listeners = new Set<() => void>();

function read(): Saved | null {
  try {
    const saved = JSON.parse(sessionStorage.getItem(KEY) ?? "null") as Saved | null;
    ended = saved !== null && new Date(saved.expiresAt) <= new Date();
    return ended ? null : saved;
  } catch {
    return null;
  }
}

function change(next: Saved | null): void {
  current = next;
  if (next) sessionStorage.setItem(KEY, JSON.stringify(next));
  else sessionStorage.removeItem(KEY);
  for (const listener of listeners) listener();
}

export const session = {
  token: () => current?.token ?? null,
  /** True after the server ended the login, so the login page can explain why it is there. */
  hasEnded: () => ended,
  start({ access_token, expires_at }: AdminToken): void {
    ended = false;
    change({ token: access_token, expiresAt: expires_at });
  },
  end(token: string): void {
    if (current?.token !== token) return; // A newer login must not be lost to an old request.
    ended = true;
    change(null);
  },
  /** Forgets the login in this browser. `logOut` in client.ts also ends it on the server. */
  forget(): void {
    ended = false;
    change(null);
  },
  subscribe(listener: () => void): () => void {
    listeners.add(listener);
    return () => listeners.delete(listener);
  },
};
