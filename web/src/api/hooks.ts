import {
  keepPreviousData,
  type QueryClient,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import { api, type Query, withQuery } from "./client";
import type { BusinessSettings } from "./types";

type GetOptions = { enabled?: boolean; refetchInterval?: number; keepPrevious?: boolean };

/** Loads data. The address is the cache key, so equal requests are made only once. */
export function useGet<Result>(path: string, query?: Query, options: GetOptions = {}) {
  const { keepPrevious, ...rest } = options;
  const address = withQuery(path, query);
  return useQuery({
    queryKey: [address],
    queryFn: ({ signal }) => api<Result>("GET", address, { signal }),
    placeholderData: keepPrevious ? keepPreviousData : undefined,
    ...rest,
  });
}

/**
 * Saves something. Afterwards everything on screen is loaded again, because one change can
 * show up in many places: a cancelled booking changes the planner, the lists and the emails.
 */
export function useSave<Input, Result>(
  save: (input: Input) => Promise<Result>,
  onSaved?: (result: Result, input: Input) => void,
) {
  const queries = useQueryClient();
  return useMutation({
    mutationFn: save,
    onSuccess: async (result, input) => {
      await refreshAll(queries);
      onSaved?.(result, input);
    },
    // A refusal often means that the screen is out of date.
    onError: () => void refreshAll(queries),
  });
}

const refreshAll = (queries: QueryClient) => queries.invalidateQueries();

/** Loaded before any screen is shown, so screens can rely on it. */
export function useSettings(): BusinessSettings {
  const { data } = useGet<BusinessSettings>("/admin/settings");
  if (!data) throw new Error("Settings are used before they are loaded");
  return data;
}
