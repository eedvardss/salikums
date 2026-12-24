import { useCallback, useEffect, useState } from "react";
import { flushSync } from "react-dom";
import type { Profile } from "@shared/lib/types";
import { loadCompanySanctions } from "@shared/lib/company-sanctions-load";
import type { CompanySanctions } from "@shared/lib/sanctions";

/** undefined: still loading; null: could not be loaded. */
export type LoadedSanctions = CompanySanctions | null | undefined;

/**
 * Mounts the report only while the browser prints, for the button and for
 * Ctrl+P alike, with the sanctions screening it needs already loaded.
 */
export function usePrinting(data: Profile) {
  const id = data.company.registration_number;
  const [mounted, setMounted] = useState(false);
  const [busy, setBusy] = useState(false);
  const [sanctions, setSanctions] = useState<LoadedSanctions>(undefined);
  const loadSanctions = useCallback(async () => {
    if (!data.sanctions_lists) return;
    const body = await loadCompanySanctions(id);
    setSanctions(body);
    return body;
  }, [id, data.sanctions_lists]);

  // Loaded ahead of time so that Ctrl+P finds the screening ready.
  useEffect(() => {
    void loadSanctions();
  }, [loadSanctions]);
  useEffect(() => {
    const before = () => flushSync(() => setMounted(true));
    const after = () => {
      setMounted(false);
      setBusy(false);
    };
    window.addEventListener("beforeprint", before);
    window.addEventListener("afterprint", after);
    return () => {
      window.removeEventListener("beforeprint", before);
      window.removeEventListener("afterprint", after);
    };
  }, []);
  useEffect(() => {
    document.documentElement.classList.toggle("print-report-active", mounted);
    return () =>
      document.documentElement.classList.remove("print-report-active");
  }, [mounted]);

  const print = async () => {
    setBusy(true);
    await loadSanctions();
    flushSync(() => setMounted(true));
    window.print();
  };
  return { mounted, busy, sanctions, print };
}
