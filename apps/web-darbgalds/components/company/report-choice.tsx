import { reportLabel } from "@shared/lib/format";
import { periodCaption } from "@shared/lib/financial";
import Select from "@shared/components/select";
import type { Overview } from "./use-overview";

/** Which annual report the figures describe; type and currency only when there is a choice. */
export default function ReportChoice({ overview }: { overview: Overview }) {
  const { selection, selected, series } = overview;
  if (!selected) return null;
  const { types, currencies } = selection;
  return (
    <>
      {types.length > 1 && (
        <Select
          label="Pārskata veids"
          value={selection.type}
          onValueChange={selection.chooseType}
          options={types.map((type) => ({
            value: type,
            label: reportLabel(type),
          }))}
        />
      )}
      {currencies.length > 1 && (
        <Select
          label="Valūta"
          value={selection.currency}
          onValueChange={selection.chooseCurrency}
          options={currencies.map((currency) => ({
            value: currency,
            label: currency,
          }))}
        />
      )}
      <Select
        label="Pārskata gads"
        value={selected.id}
        onValueChange={selection.chooseYear}
        options={series.map((report) => {
          const period = periodCaption(report, series);
          return {
            value: report.id,
            label: period ? `${report.year} · ${period}` : String(report.year),
            triggerLabel: String(report.year),
          };
        })}
      />
    </>
  );
}
