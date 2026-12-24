import type { ReactNode } from "react";

/** How figures are calculated, on request. */
export function MethodNotes({ children }: { children: ReactNode }) {
  return (
    <details className="registry-source">
      <summary>Metode</summary>
      {children}
    </details>
  );
}
