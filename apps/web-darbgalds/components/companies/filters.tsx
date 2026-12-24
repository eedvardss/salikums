"use client";
import IndustryPicker from "@shared/components/industry-picker";
import LocationPicker from "@shared/components/location-picker";
import SelectField from "../select-field";
import { RailFields, RailGroup } from "../workbench/rail";
import type { DiscoveryFilterState } from "@shared/components/companies/use-discovery-filters";
import type { DiscoveryOptions } from "@shared/components/companies/use-discovery-options";

const statusOptions = [
  { value: "active", label: "Aktīvie" },
  { value: "inactive", label: "Neaktīvie" },
  { value: "all", label: "Visi statusi" },
];

/** What the company list is narrowed by: place, industry, size, year and status. */
export default function DiscoveryFilters({
  filters,
  options,
}: {
  filters: DiscoveryFilterState;
  options: DiscoveryOptions | null;
}) {
  const { draft, invalid, setFilter } = filters;
  const flags = options?.flags?.filter((flag) => flag.available) ?? [];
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
            options={(options?.years ?? []).map((year) => ({
              value: String(year),
              label: String(year),
            }))}
            onChange={(year) => setFilter("year", year, 0)}
          />
          {flags.length > 0 && (
            <SelectField
              label="Atzīme"
              value={draft.flag || "all"}
              options={[{ value: "all", label: "Visi" }, ...flags]}
              onChange={(flag) =>
                setFilter("flag", flag === "all" ? "" : flag, 0)
              }
            />
          )}
          <SelectField
            label="Statuss"
            value={draft.status}
            options={statusOptions}
            onChange={(status) => setFilter("status", status, 0)}
          />
        </RailFields>
      </RailGroup>
    </form>
  );
}

function RangeField({
  legend,
  name,
  min,
  max,
  onMinChange,
  onMaxChange,
}: {
  legend: string;
  name: string;
  min: string;
  max: string;
  onMinChange: (value: string) => void;
  onMaxChange: (value: string) => void;
}) {
  return (
    <fieldset className="field">
      <legend>{legend}</legend>
      <div className="field-range">
        <input
          aria-label={`${name} no`}
          type="number"
          min="0"
          step="any"
          value={min}
          onChange={(event) => onMinChange(event.target.value)}
          placeholder="No"
        />
        –
        <input
          aria-label={`${name} līdz`}
          type="number"
          min="0"
          step="any"
          value={max}
          onChange={(event) => onMaxChange(event.target.value)}
          placeholder="Līdz"
        />
      </div>
    </fieldset>
  );
}
