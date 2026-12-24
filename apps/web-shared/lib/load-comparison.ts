import type { Profile } from "./types";
import { fetchApi } from "./api";

type Params = Record<string, string | string[] | undefined>;

async function load(id: string | undefined) {
  if (!id) return { data: null, error: "" };
  if (!/^\d{11}$/.test(id))
    return { data: null, error: "Pārbaudi uzņēmuma reģistrācijas numuru." };
  try {
    const response = await fetchApi(`companies/${id}`);
    if (response.status === 404)
      return { data: null, error: "Uzņēmums nav atrasts. Izvēlies citu." };
    if (!response.ok) throw new Error();
    return { data: (await response.json()) as Profile, error: "" };
  } catch {
    return {
      data: null,
      error: "Neizdevās ielādēt uzņēmumu. Mēģini vēlreiz vai izvēlies citu.",
    };
  }
}

/** Both companies named in the address, and why one of them is missing. */
export async function loadComparison(params: Params) {
  const left = typeof params.left === "string" ? params.left : undefined;
  const right = typeof params.right === "string" ? params.right : undefined;
  const same = right !== undefined && right === left;
  const [a, b] = await Promise.all([
    load(left),
    load(same ? undefined : right),
  ]);
  return {
    /** A new pair starts the page over. */
    key: `${left}:${right}`,
    left: a.data,
    right: b.data,
    errors: [
      a.error,
      same && right ? "Izvēlies divus dažādus uzņēmumus." : b.error,
    ] as [string, string],
  };
}
