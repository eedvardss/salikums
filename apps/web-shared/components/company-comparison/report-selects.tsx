import { reportLabel } from "../../lib/format";
import Select from "../select";
import type { useComparableReports } from "./use-comparable-reports";

type Selection = ReturnType<typeof useComparableReports>;

/** Individual or consolidated reports; nothing when there is only one kind. */
export function KindSelect({
  kind,
  kinds,
  onChange,
}: {
  kind: string;
  kinds: string[];
  onChange: (kind: string) => void;
}) {
  if (kinds.length < 2) return null;
  return (
    <Select
      label="Pārskata veids"
      value={kind}
      options={kinds.map((k) => ({ value: k, label: reportLabel(k) }))}
      onValueChange={onChange}
    />
  );
}

export function YearSelect({ selection }: { selection: Selection }) {
  const { years, year, chooseYear } = selection;
  if (!years.length) return null;
  return (
    <Select
      label="Salīdzinājuma gads"
      value={String(year)}
      options={years.map((y) => ({ value: String(y), label: String(y) }))}
      onValueChange={(y) => chooseYear(Number(y))}
    />
  );
}

/** Nothing when every report is in one currency. */
export function CurrencySelect({ selection }: { selection: Selection }) {
  const { currencies, currency, chooseCurrency } = selection;
  if (currencies.length < 2) return null;
  return (
    <Select
      label="Salīdzinājuma valūta"
      value={currency}
      options={currencies.map((c) => ({ value: c, label: c }))}
      onValueChange={chooseCurrency}
    />
  );
}
