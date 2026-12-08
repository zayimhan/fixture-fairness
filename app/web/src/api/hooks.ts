// TanStack Query hooks, one per endpoint. Results of the solver are deterministic (fixed
// seeds), so they never go stale and are not retried; the query key holds the whole
// request, so changing the season or a control asks the server again and going back
// shows the cached answer at once. Solver calls do not take the abort signal: leaving a
// screen during a long solve keeps the request alive, and its answer is cached.
import { keepPreviousData, QueryClient, useQuery } from "@tanstack/react-query";
import { apiGet, apiPost } from "./client";
import type {
  ExampleInfo,
  ExampleOut,
  PlanIn,
  PlanOut,
  RealIn,
  RealOut,
  RescheduleIn,
  RescheduleOut,
  RevealIn,
  RevealOut,
  SeasonDict,
  ValidateOut,
} from "./types";

export function makeQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: { staleTime: Infinity, gcTime: 30 * 60_000, retry: false, refetchOnWindowFocus: false },
    },
  });
}

export function useExamples() {
  return useQuery({
    queryKey: ["examples"],
    queryFn: ({ signal }) => apiGet<ExampleInfo[]>("/api/season/examples", signal),
  });
}

export function fetchExample(name: string): Promise<ExampleOut> {
  return apiGet<ExampleOut>(`/api/season/examples/${encodeURIComponent(name)}`);
}

export function useValidate(season: SeasonDict) {
  return useQuery({
    queryKey: ["validate", season],
    queryFn: ({ signal }) => apiPost<ValidateOut>("/api/season/validate", { season }, signal),
    placeholderData: keepPreviousData,
  });
}

export function fromYaml(text: string): Promise<{ season: Record<string, unknown> }> {
  return apiPost("/api/season/from-yaml", { text });
}

export function toYaml(season: SeasonDict): Promise<{ text: string }> {
  return apiPost("/api/season/to-yaml", { season });
}

export function usePlan(body: PlanIn | undefined) {
  return useQuery({
    queryKey: ["plan", body],
    queryFn: () => apiPost<PlanOut>("/api/plan", body),
    enabled: body !== undefined,
    placeholderData: keepPreviousData,
  });
}

export function useReschedule(body: RescheduleIn | undefined) {
  return useQuery({
    queryKey: ["reschedule", body],
    queryFn: () => apiPost<RescheduleOut>("/api/reschedule", body),
    enabled: body !== undefined,
  });
}

export function useReveal(body: RevealIn | undefined) {
  return useQuery({
    queryKey: ["reveal", body],
    queryFn: () => apiPost<RevealOut>("/api/reveal", body),
    enabled: body !== undefined,
  });
}

export function useReal(body: RealIn | undefined) {
  return useQuery({
    queryKey: ["real", body],
    queryFn: () => apiPost<RealOut>("/api/real", body),
    enabled: body !== undefined,
  });
}
