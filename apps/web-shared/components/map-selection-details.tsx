"use client";
import Link from "next/link";
import ScrollResults from "@/components/scroll-results";
import { MapInfoFooter, MapInfoItem } from "./map-info";
import MapPropertyContext from "./map-property-context";
import PlaceUtilities from "./place-utilities";
import type { AddressDetail } from "./use-map-selection";
import type { PropertyFeature } from "../lib/map-property-context";
import type { MapSelection } from "../lib/map-url-state";

/** What a site's panel for the searched address or company shows and does. */
export type MapSelectionPanelProps = {
  selection: MapSelection;
  detail: AddressDetail | null;
  loading: boolean;
  error: string;
  hidden: boolean;
  propertySelected: boolean;
  onClose: () => void;
  onRetry: () => void;
  onLoadMore: () => void;
  onOpenHistory: () => void;
  onPropertyChange: (feature: PropertyFeature | null) => void;
};

/** Safety cap on the infinite list when the API does not report `has_more`. */
const MAX_LISTED_COMPANIES = 100000;

function companiesSummary(selection: MapSelection, total: number) {
  if (selection.kind === "company")
    return total === 1
      ? "cits uzņēmums šajā adresē"
      : "citi uzņēmumi šajā adresē";
  return total === 1 ? "uzņēmums šajā adresē" : "uzņēmumi šajā adresē";
}

/** The panel's heading, as far as the details are loaded. */
export const selectionTitle = (
  { kind }: MapSelection,
  detail: AddressDetail | null,
) =>
  (kind === "company" && detail?.company?.name) ||
  detail?.address?.label ||
  detail?.company?.address ||
  "Ielādē adresi…";

export const selectionLabels = ({ kind }: MapSelection) =>
  kind === "company"
    ? { panel: "Izvēlētais uzņēmums", close: "Aizvērt uzņēmuma informāciju" }
    : { panel: "Izvēlētā adrese", close: "Aizvērt adreses informāciju" };

/** A company's legal address, under its name. */
export function SelectionLegalAddress({
  selection,
  detail,
}: {
  selection: MapSelection;
  detail: AddressDetail | null;
}) {
  if (selection.kind !== "company" || !detail?.company?.name) return null;
  return (
    <p className="map-caption">
      Juridiskā adrese: {detail.address?.label || detail.company.address}
    </p>
  );
}

/** Below the heading: the property and utilities at the address, its companies and the sources. */
export default function MapSelectionDetails({
  selection,
  detail,
  loading,
  error,
  propertySelected,
  onLoadMore,
  onPropertyChange,
}: Pick<
  MapSelectionPanelProps,
  | "selection"
  | "detail"
  | "loading"
  | "error"
  | "propertySelected"
  | "onLoadMore"
  | "onPropertyChange"
>) {
  const companies = detail?.registered_companies;
  return (
    <>
      {detail && companies && (
        <>
          {detail.map_point && (
            <MapPropertyContext
              point={{
                lng: detail.map_point.longitude,
                lat: detail.map_point.latitude,
              }}
              preferParcel
              onSelectionChange={onPropertyChange}
            />
          )}
          <PlaceUtilities
            address={detail.address?.label || detail.company?.address}
          />
          {!propertySelected && companies.total > 0 && (
            <details className="map-address-companies">
              <summary>
                {companies.total} {companiesSummary(selection, companies.total)}
              </summary>
              <ScrollResults
                label="Adresē reģistrētie uzņēmumi"
                className="map-company-list"
                hasMore={
                  companies.has_more ??
                  (companies.items.length < companies.total &&
                    companies.items.length < MAX_LISTED_COMPANIES)
                }
                loading={loading}
                error={error}
                resetKey={`${selection.kind}:${selection.id}`}
                onLoadMore={onLoadMore}
              >
                {companies.items.map((item) => (
                  <Link
                    key={item.registration_number}
                    href={`/company/${item.registration_number}`}
                  >
                    <span>{item.name}</span>
                    <small>
                      {item.registration_number} ·{" "}
                      {item.status === "active" ? "Aktīvs" : "Neaktīvs"}
                    </small>
                  </Link>
                ))}
              </ScrollResults>
            </details>
          )}
          {companies.limited && (
            <p className="map-caption">
              Sasniegta saraksta robeža. Pārējos uzņēmumus atrodi uzņēmumu
              meklēšanā.
            </p>
          )}
          <MapInfoItem title="Juridiskā adrese · saistība un avots" order={60}>
            <p className="map-caption">
              Juridiskā adrese neapliecina īpašumtiesības vai darbības vietu.
            </p>
            {detail.source && (
              <a
                className="map-source-link"
                href={detail.source.url}
                target="_blank"
                rel="noreferrer"
              >
                {detail.source.publisher} · {detail.source.licence} ↗
              </a>
            )}
          </MapInfoItem>
        </>
      )}
      <MapInfoFooter
        title="Avoti un aprēķini"
        hint="Avoti, datumi, licences un oficiālie nosaukumi"
      />
    </>
  );
}
