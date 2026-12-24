import { classes } from "@design/competitor-comparison";
import Select from "../select";
import type { IndustryQuery } from "./use-industry-comparison";

/** How widely "the same industry" is read, and the report year compared. */
export function IndustryFilters({
  query,
  years,
  canWiden,
  onChange,
}: {
  query: IndustryQuery;
  years: number[];
  /** False when the industry code is already as wide as a division. */
  canWiden: boolean;
  onChange: (patch: Partial<IndustryQuery>) => void;
}) {
  return (
    <div className={classes.filters}>
      {canWiden && (
        <Select
          label="Nozares tvērums"
          value={query.scope}
          onValueChange={(v) => onChange({ scope: v })}
          options={[
            { value: "class", label: "Tā pati nozare" },
            { value: "division", label: "Plašāka nozare" },
          ]}
        />
      )}
      {years.length > 0 && (
        <Select
          label="Konkurentu pārskata gads"
          value={String(query.year)}
          onValueChange={(v) => onChange({ year: Number(v) })}
          options={years.map((v) => ({
            value: String(v),
            label: String(v),
          }))}
        />
      )}
    </div>
  );
}
