"use client";
import { useState } from "react";
import { Search, SlidersHorizontal } from "lucide-react";
import { panelFields } from "@shared/lib/discovery";
import IndustryPicker from "@shared/components/industry-picker";
import LocationPicker from "@shared/components/location-picker";
import Select from "@shared/components/select";
import type { DiscoveryFilterState } from "@shared/components/companies/use-discovery-filters";
import type { DiscoveryOptions } from "@shared/components/companies/use-discovery-options";

const statusOptions = [
  { value: "active", label: "Aktīvie" },
  { value: "inactive", label: "Neaktīvie" },
  { value: "all", label: "Visi statusi" },
];

/** Search field and the folding filter panel of the company list. */
export default function DiscoveryFilterForm({
  filters,
  options,
  query,
}: {
  filters: DiscoveryFilterState;
  options: DiscoveryOptions | null;
  /** The applied URL query; its filters open the panel on arrival. */
  query: string;
}) {
  const [panelOpen, setPanelOpen] = useState(() => {
    const params = new URLSearchParams(query);
    return panelFields.some((field) => params.has(field));
  });
  const { draft, invalid, hasPanelFilters, setFilter } = filters;
  return (
    <form
      ref={filters.form}
      className="discovery-form"
      data-filters-open={panelOpen || undefined}
      onSubmit={(event) => {
        event.preventDefault();
        if (!invalid) filters.apply();
      }}
      role="search"
      aria-label="Uzņēmumu atlase"
    >
      <div className="discovery-bar">
        <div className="discovery-search">
          <Search size={19} />
          <input
            aria-label="Nosaukums vai reģistrācijas numurs"
            placeholder="Nosaukums vai reģistrācijas numurs"
            value={draft.q}
            onChange={(event) => setFilter("q", event.target.value)}
            maxLength={200}
          />
        </div>
        <button
          type="button"
          className="filters-toggle"
          aria-expanded={panelOpen}
          aria-controls="discovery-filter-panel"
          onClick={() => setPanelOpen((open) => !open)}
        >
          <SlidersHorizontal size={16} aria-hidden="true" />
          Filtri
          {hasPanelFilters && <i aria-label="Aktīvi filtri" />}
        </button>
      </div>
      <div
        id="discovery-filter-panel"
        className="discovery-filter-panel"
        data-open={panelOpen || undefined}
        inert={!panelOpen}
      >
        <div>
          <div className="discovery-filters">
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
            <RangeFilter
              legend="Apgrozījums, EUR"
              name="Apgrozījums"
              min={draft.turnover_min}
              max={draft.turnover_max}
              onMinChange={(value) => setFilter("turnover_min", value)}
              onMaxChange={(value) => setFilter("turnover_max", value)}
            />
            <RangeFilter
              legend="Darbinieki"
              name="Darbinieki"
              min={draft.employees_min}
              max={draft.employees_max}
              onMinChange={(value) => setFilter("employees_min", value)}
              onMaxChange={(value) => setFilter("employees_max", value)}
            />
          </div>
          <div className="discovery-actions">
            {options && (
              <Select
                label="Pārskata gads"
                showLabel
                value={draft.year || String(options.default_year || "")}
                options={options.years.map((year) => ({
                  value: String(year),
                  label: String(year),
                }))}
                onValueChange={(year) => setFilter("year", year, 0)}
              />
            )}
            {options?.flags?.some((flag) => flag.available) && (
              <Select
                label="Atzīme"
                showLabel
                value={draft.flag || "all"}
                options={[
                  { value: "all", label: "Visi" },
                  ...options.flags
                    .filter((flag) => flag.available)
                    .map(({ value, label }) => ({ value, label })),
                ]}
                onValueChange={(flag) =>
                  setFilter("flag", flag === "all" ? "" : flag, 0)
                }
              />
            )}
            <Select
              label="Statuss"
              showLabel
              value={draft.status}
              options={statusOptions}
              onValueChange={(status) => setFilter("status", status, 0)}
            />
            {(hasPanelFilters || query) && (
              <button
                type="button"
                className="text-button"
                onClick={filters.clear}
              >
                Notīrīt filtrus
              </button>
            )}
          </div>
        </div>
      </div>
      {invalid && (
        <p className="browse-error" role="alert">
          Diapazona sākums pārsniedz beigas.
        </p>
      )}
    </form>
  );
}

function RangeFilter({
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
    <fieldset>
      <legend>{legend}</legend>
      <div className="range-inputs">
        <input
          aria-label={`${name} no`}
          type="number"
          min="0"
          step="any"
          value={min}
          onChange={(event) => onMinChange(event.target.value)}
          placeholder="No"
        />
        <span>–</span>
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
