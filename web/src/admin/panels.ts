import { useCallback } from "react";
import { useSearchParams } from "react-router";

type PanelName = "booking" | "customer" | "new" | "email";

/** Which side panel is open is part of the address, so links, refresh and "back" work. */
export function usePanel(name: PanelName) {
  const [params, setParams] = useSearchParams();
  const setValue = useCallback(
    (value: string | null, close: PanelName[] = []) => {
      setParams((previous) => {
        const next = new URLSearchParams(previous);
        for (const other of close) next.delete(other);
        if (value) next.set(name, value);
        else next.delete(name);
        return next;
      });
    },
    [name, setParams],
  );
  return [params.get(name), setValue] as const;
}

/** List filters in the address. Changing one starts again at the first page. */
export function useFilters() {
  const [params, setParams] = useSearchParams();
  const setFilters = useCallback(
    (changes: Record<string, string | null>) => {
      setParams(
        (previous) => {
          const next = new URLSearchParams(previous);
          if (!("page" in changes)) next.delete("page");
          for (const [name, value] of Object.entries(changes)) {
            if (value) next.set(name, value);
            else next.delete(name);
          }
          return next;
        },
        { replace: true },
      );
    },
    [setParams],
  );
  const setPage = useCallback(
    (page: number) => setFilters({ page: page > 0 ? String(page + 1) : null }),
    [setFilters],
  );
  const get = (name: string) => params.get(name) ?? "";
  const page = Math.max(0, (Math.trunc(Number(params.get("page"))) || 1) - 1);
  return { get, setFilters, page, setPage };
}
