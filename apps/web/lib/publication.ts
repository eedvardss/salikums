const off = new Set(["", "false", "0", "no", "off"]);
const on = new Set(["true", "1", "yes", "on"]);

/**
 * Whether natural persons are published. Mirrors the backend's
 * `person_publication_enabled()`: always in local development, in a declared
 * public deployment (`ATLAS_PUBLIC_MODE`) only once
 * `ATLAS_PERSON_PUBLICATION_APPROVED=true`. Otherwise this is company-only mode.
 * Server-side display switch only; the API enforces the same rule.
 */
export function personsPublished(
  env: Record<string, string | undefined> = process.env,
): boolean {
  const mode = (env.ATLAS_PUBLIC_MODE ?? "").trim().toLowerCase();
  if (off.has(mode)) return true;
  return (
    on.has(mode) &&
    (env.ATLAS_PERSON_PUBLICATION_APPROVED ?? "").trim().toLowerCase() ===
      "true"
  );
}
