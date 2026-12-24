"use client";
import Link from "next/link";
import { ArrowUpRight } from "lucide-react";
import MapPanelHeader from "@/components/map-panel-header";
import ScrollResults from "@/components/scroll-results";
import MapPropertyContext from "@/components/map-property-context";
import PlaceUtilities from "@/components/place-utilities";
import { MapInfoFooter, MapInfoItem } from "@shared/components/map-info";
import { MapHistoryShortcut } from "./map-object-panel";
import type { AddressDetail } from "./use-map-selection";
import type { MapSelection } from "@shared/lib/map-url-state";
import type { PropertyFeature } from "@shared/lib/map-property-context";

/** Safety cap on the infinite list when the API does not report `has_more`. */
const MAX_LISTED_COMPANIES = 100000;

function companiesSummary(selection: MapSelection, total: number) {
  if (selection.kind === "company")
    return total === 1
      ? "cits uzņēmums šajā adresē"
      : "citi uzņēmumi šajā adresē";
  return total === 1 ? "uzņēmums šajā adresē" : "uzņēmumi šajā adresē";
}

/** The searched address or company: legal address, place context, companies. */
export default function MapSelectionPanel({
  selection,
  detail,
  loading,
  error,
  hidden,
  propertySelected,
  onClose,
  onRetry,
  onLoadMore,
  onOpenHistory,
  onPropertyChange,
}: {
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
}) {
  const company = selection.kind === "company";
  const companies = detail?.registered_companies;
  return (
    <section
      id="map-selection-details"
      className="map-detail-panel"
      hidden={hidden}
      aria-label={company ? "Izvēlētais uzņēmums" : "Izvēlētā adrese"}
      aria-busy={loading}
    >
      <MapPanelHeader
        title={
          (company && detail?.company?.name) ||
          detail?.address?.label ||
          detail?.company?.address ||
          "Ielādē adresi…"
        }
        closeLabel={
          company
            ? "Aizvērt uzņēmuma informāciju"
            : "Aizvērt adreses informāciju"
        }
        onClose={onClose}
      />
      {detail && (company || detail.map_point) && (
        <div className="map-actions">
          {company && (
            <Link className="text-action" href={`/company/${selection.id}`}>
              Uzņēmuma lapa <ArrowUpRight size={16} aria-hidden="true" />
            </Link>
          )}
          {detail.map_point && <MapHistoryShortcut onOpen={onOpenHistory} />}
        </div>
      )}
      {company && detail?.company?.name && (
        <p className="map-caption">
          Juridiskā adrese: {detail.address?.label || detail.company.address}
        </p>
      )}
      {error && (
        <p role="alert">
          {error}{" "}
          <button type="button" className="text-button" onClick={onRetry}>
            Mēģināt vēlreiz
          </button>
        </p>
      )}
      {detail && companies && (
        <>
          {!detail.map_point && (
            <p className="map-caption">
              Oficiālo adreses punktu nevarējām apstiprināt.
            </p>
          )}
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
    </section>
  );
}
