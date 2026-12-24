import { useEffect, useMemo, useState } from "react";
import type { Financial, Profile } from "@shared/lib/types";
import { altmanZ, type CapitalRow } from "@shared/lib/risk-indicator";
import { companySignals } from "@shared/lib/signals";
import { loadCompanySanctions } from "@shared/lib/company-sanctions-load";
import { checkedLists, type CompanySanctions } from "@shared/lib/sanctions";

/** Sanctions-list match counts, fetched once for the signal count. */
function useSanctions(company: string, enabled: boolean) {
  const [result, setResult] = useState<CompanySanctions | null>(null);
  useEffect(() => {
    if (!enabled) return;
    let current = true;
    loadCompanySanctions(company).then((body) => {
      if (current && body?.available) setResult(body);
    });
    return () => {
      current = false;
    };
  }, [company, enabled]);
  return result;
}

/** The Altman Z″ indicator of a report and the official flags about the company. */
export function useCompanySignals(data: Profile, selected?: Financial) {
  const id = data.company.registration_number;
  const capital = data.sections.find((s) => s.id === "equity_capitals")
    ?.rows as CapitalRow[] | undefined;
  const altman = useMemo(
    () => altmanZ(selected, data.financials, data.company.industry, capital),
    [selected, data.financials, data.company.industry, capital],
  );
  const sanctions = useSanctions(id, Boolean(data.sanctions_lists));
  const signals = companySignals(
    data,
    selected,
    sanctions
      ? { counts: sanctions.counts, lists: checkedLists(sanctions.checked) }
      : null,
  );
  return { altman, signals };
}
