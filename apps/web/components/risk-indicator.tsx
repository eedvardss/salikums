"use client";
import type { Financial, Profile } from "@shared/lib/types";
import { useCompanySignals } from "@shared/components/use-company-signals";
import { AltmanIndicator } from "./risk-indicator/altman-indicator";
import { SignalList } from "./risk-indicator/signal-list";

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
  const { altman, signals } = useCompanySignals(data, selected);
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
