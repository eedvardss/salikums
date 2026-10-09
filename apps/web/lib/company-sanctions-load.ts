import type { CompanySanctions } from "./sanctions.ts";

const loads = new Map<string, Promise<CompanySanctions | null>>();

/**
 * The sanctions screening of one company, fetched once per page visit and
 * shared by the signal count and the printed report. Failures resolve to null
 * and are retried by the next call.
 */
export function loadCompanySanctions(id: string) {
  let load = loads.get(id);
  if (!load) {
    load = fetch(`/api/v1/companies/${id}/sanctions`)
      .then((response) => (response.ok ? response.json() : null))
      .catch(() => null)
      .then((body: CompanySanctions | null) => {
        if (!body) loads.delete(id);
        return body;
      });
    loads.set(id, load);
  }
  return load;
}
