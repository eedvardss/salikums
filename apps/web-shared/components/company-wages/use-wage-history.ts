import { useMemo, useState } from "react";
import {
  wageChangeText,
  wageChartPoints,
  wageForYear,
  type Wages,
} from "../../lib/wages";

/** The estimates by quarter or by year, and the one that belongs to the report year. */
export function useWageHistory(wages: Wages, year?: number) {
  const kinds = [...new Set(wages.history.map((point) => point.period_kind))];
  const preferredKind = wageForYear(wages, year)?.period_kind || "annual";
  const [choice, setChoice] = useState({ year, kind: preferredKind });
  const chosenKind = choice.year === year ? choice.kind : preferredKind;
  const kind = kinds.includes(chosenKind) ? chosenKind : kinds[0] || chosenKind;
  const rows = useMemo(
    () =>
      wages.history
        .filter((point) => point.period_kind === kind)
        .sort((a, b) => b.period.localeCompare(a.period)),
    [wages.history, kind],
  );
  const points = useMemo(
    () => wageChartPoints(wages.history, kind),
    [wages.history, kind],
  );
  // Of the chosen report year, or simply the latest without one.
  const current =
    year == null ? rows[0] || null : wageForYear(wages, year, kind);
  return {
    kinds,
    kind,
    setKind: (value: typeof kind) => setChoice({ year, kind: value }),
    /** Newest first. */
    rows,
    points,
    current,
    /** How much `current` changed, in words. */
    change: wageChangeText(current),
    /** The estimate whose calculation is explained. */
    source: current || rows[0] || wages.latest,
  };
}
