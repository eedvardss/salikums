const apiBase = process.env.API_URL || "http://127.0.0.1:8100";

/** Uncached server-side GET of a backend `/api/v1/` path (browsers use the rewrite). */
export const fetchApi = (path: string) =>
  fetch(`${apiBase}/api/v1/${path}`, { cache: "no-store" });
