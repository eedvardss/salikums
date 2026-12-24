"use client";
import Link from "next/link";
import { ArrowUpRight, X } from "lucide-react";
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
      <button
        className="map-panel-close"
        aria-label={
          company
            ? "Aizvērt uzņēmuma informāciju"
            : "Aizvērt adreses informāciju"
        }
        onClick={onClose}
      >
        <X size={18} />
      </button>
      <span className="map-eyebrow">{company ? "Uzņēmums" : "Adrese"}</span>
      <h1>
        {(company && detail?.company?.name) ||
          detail?.address?.label ||
          detail?.company?.address ||
          "Ielādē adresi…"}
      </h1>
      {detail?.map_point && <MapHistoryShortcut onOpen={onOpenHistory} />}
      {company && detail?.company?.name && (
        <p className="map-caption">
          Juridiskā adrese: {detail.address?.label || detail.company.address}
        </p>
      )}
      {error && (
        <p role="alert">
          {error} <button onClick={onRetry}>Mēģināt vēlreiz</button>
        </p>
      )}
      {detail && companies && (
        <>
          {!detail.map_point && (
            <p>Oficiālo adreses punktu nevarējām apstiprināt.</p>
          )}
          {company && (
            <Link
              className="map-profile-link"
              href={`/company/${selection.id}`}
            >
              Uzņēmuma profils <ArrowUpRight size={15} />
            </Link>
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
