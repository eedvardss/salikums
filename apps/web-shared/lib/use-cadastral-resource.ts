"use client";

import { useCallback, useEffect, useState } from "react";

type State<T> = { key: string; data?: T; error?: string };

/**
 * One cadastral object's data from /api/v1/map/cadastre/{endpoint}/{kind}/{reference}:
 * validated reference, abortable request with a 150 s ceiling, retry, and results
 * keyed to the current object so a slow reply never shows under the next one.
 */
export function useCadastralResource<T>(
  endpoint: "details" | "profile",
  kind: "parcel" | "building",
  reference: string,
  parse: (raw: unknown, kind: "parcel" | "building", reference: string) => T,
  errorMessage: string,
) {
  const key = `${kind}:${reference}`;
  const valid = (kind === "parcel" ? /^\d{11}$/ : /^\d{14}$/).test(reference);
  const [state, setState] = useState<State<T>>({ key: "" });
  const [attempt, setAttempt] = useState(0);
  const retry = useCallback(() => setAttempt((n) => n + 1), []);
  useEffect(() => {
    if (!valid) return;
    const controller = new AbortController();
    let active = true;
    const timeout = window.setTimeout(() => controller.abort(), 150_000);
    setState({ key });
    fetch(`/api/v1/map/cadastre/${endpoint}/${kind}/${reference}`, {
      signal: controller.signal,
      cache: "no-store",
    })
      .then(async (response) => {
        if (!response.ok) throw new Error(`Cadastral ${endpoint} unavailable`);
        return parse(await response.json(), kind, reference);
      })
      .then((data) => {
        if (active) setState({ key, data });
      })
      .catch(() => {
        if (active) setState({ key, error: errorMessage });
      })
      .finally(() => window.clearTimeout(timeout));
    return () => {
      active = false;
      controller.abort();
      window.clearTimeout(timeout);
    };
    // `parse` and `errorMessage` are module constants at every call site.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [endpoint, kind, reference, key, valid, attempt]);
  const current = state.key === key ? state : { key };
  return {
    data: current.data,
    error: current.error,
    loading: valid && !current.data && !current.error,
    retry,
  };
}
