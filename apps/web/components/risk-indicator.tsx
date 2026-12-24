"use client";
import { useEffect, useMemo, useState } from "react";
import type { Financial, Profile } from "@shared/lib/types";
import { altmanZ, type CapitalRow } from "@shared/lib/risk-indicator";
import { companySignals } from "@shared/lib/signals";
import { loadCompanySanctions } from "@shared/lib/company-sanctions-load";
import { checkedLists, type CompanySanctions } from "@shared/lib/sanctions";
import { AltmanIndicator } from "./risk-indicator/altman-indicator";
import { SignalList } from "./risk-indicator/signal-list";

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

/**
 * The Altman Z″ indicator for the selected report and a count of existing
 * official flags. Both stay out of the way: nothing renders without data.
 */
export default function RiskIndicator({
  data,
  selected,
  onOpenReport,
  onOpenSection,
}: {
  data: Profile;
  selected?: Financial;
  onOpenReport: (id: string) => void;
  onOpenSection: (key: string) => void;
}) {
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
  if (!altman && !signals.length) return null;
  return (
    <>
      {altman && (
        <AltmanIndicator altman={altman} onOpenReport={onOpenReport} />
      )}
      {signals.length > 0 && (
        <SignalList signals={signals} onOpenSection={onOpenSection} />
      )}
    </>
  );
}
