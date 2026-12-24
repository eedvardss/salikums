"use client";
import RangeField from "@shared/components/companies/range-field";
import IndustryPicker from "@shared/components/industry-picker";
import LocationPicker from "@shared/components/location-picker";
import SelectField from "../select-field";
import { RailFields, RailGroup } from "../workbench/rail";
import type { DiscoveryFilterState } from "@shared/components/companies/use-discovery-filters";
import {
  type DiscoveryOptions,
  discoveryFlagOptions,
  discoveryYearOptions,
} from "@shared/components/companies/use-discovery-options";
import { discoveryStatusOptions } from "@shared/lib/discovery";

/** What the company list is narrowed by: place, industry, size, year and status. */
export default function DiscoveryFilters({
  filters,
  options,
}: {
  filters: DiscoveryFilterState;
  options: DiscoveryOptions | null;
}) {
  const { draft, invalid, setFilter } = filters;
  const flagOptions = discoveryFlagOptions(options);
  return (
    <form
      ref={filters.form}
      aria-label="Uzņēmumu filtri"
      onSubmit={(event) => {
        event.preventDefault();
        if (!invalid) filters.apply();
      }}
    >
      <RailGroup title="Filtri">
        <RailFields>
          <LocationPicker
            value={draft.location}
            options={options?.places || []}
            onChange={(location) => setFilter("location", location)}
          />
          <IndustryPicker
            key={filters.draftVersion}
            loading={!options}
            value={draft.industry}
            options={options?.industries || []}
            onChange={(industry) => setFilter("industry", industry)}
          />
          <RangeField
            legend="Apgrozījums, EUR"
            name="Apgrozījums"
            min={draft.turnover_min}
            max={draft.turnover_max}
            onMinChange={(value) => setFilter("turnover_min", value)}
            onMaxChange={(value) => setFilter("turnover_max", value)}
          />
          <RangeField
            legend="Darbinieki"
            name="Darbinieki"
            min={draft.employees_min}
            max={draft.employees_max}
            onMinChange={(value) => setFilter("employees_min", value)}
            onMaxChange={(value) => setFilter("employees_max", value)}
          />
          {invalid && <p role="alert">Diapazona sākums pārsniedz beigas.</p>}
          <SelectField
            label="Pārskata gads"
            value={draft.year || String(options?.default_year || "")}
            options={discoveryYearOptions(options)}
            onChange={(year) => setFilter("year", year, 0)}
          />
          {flagOptions.length > 0 && (
            <SelectField
              label="Atzīme"
              value={draft.flag || "all"}
              options={flagOptions}
              onChange={(flag) =>
                setFilter("flag", flag === "all" ? "" : flag, 0)
              }
            />
          )}
          <SelectField
            label="Statuss"
            value={draft.status}
            options={discoveryStatusOptions}
            onChange={(status) => setFilter("status", status, 0)}
          />
        </RailFields>
      </RailGroup>
    </form>
  );
}
