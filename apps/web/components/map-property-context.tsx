"use client";
import { useEffect } from "react";
import { House, LandPlot } from "lucide-react";
import type {
  PropertyContext,
  PropertyFeature,
} from "@shared/lib/map-property-context";
import {
  buildingSummary,
  marketKind,
  singlePurposeCode,
} from "@shared/lib/map-property-summary";
import type { CadastralProfile } from "@shared/lib/map-cadastral-profile";
import { formatDate } from "@shared/lib/map-format";
import { showHoverShape } from "@shared/lib/map-hover-point";
import MapHoverSurface from "./map-hover-surface";
import { MapInfoItem } from "@shared/components/map-info";
import MapBuildingEnergy from "@shared/components/map-building-energy";
import MapRigaPropertyFacts from "@shared/components/map-riga-property-facts";
import MapCadastralDetails from "@shared/components/map-cadastral-details";
import MapPropertyTrade from "@shared/components/map-property-trade";
import MapPropertyConstruction from "@shared/components/map-property-construction";
import MapPropertyHeader from "./map-property-header";
import MapPropertyFindings from "@shared/components/map-property-findings";
import MapPropertyValue from "@shared/components/map-property-value";
import Select from "@shared/components/select";
import MapPropertyCompanies from "@shared/components/map-property-companies";
import PlaceAnalysisPanel from "./place-analysis";
import MapForestStands from "@shared/components/map-forest-stands";
import {
  Disclosure,
  Rows,
  SourceLine,
  ui,
} from "@shared/components/map-property-ui";
import {
  usePropertyAtPoint,
  usePropertyMapFacts,
  usePropertyRegisters,
} from "@shared/components/use-map-property";

function buildingsLabel({ buildings, limited }: PropertyContext) {
  return buildings.length === 1
    ? "Ēka"
    : `Ēkas · ${buildings.length}${limited ? "+" : ""}`;
}

/** Switches between the land, its buildings and, with several, a single building. */
function PropertySwitch({
  context,
  reference,
  isBuilding,
  onSelect,
}: {
  context: PropertyContext;
  reference: string;
  isBuilding: boolean;
  onSelect: (reference: string) => void;
}) {
  const { parcel, buildings } = context;
  // Outline the building under the pointer in the menu, unless it is the selected one.
  const outlineBuilding = (highlighted: string | null) =>
    showHoverShape(
      (highlighted &&
        highlighted !== reference &&
        buildings.find((item) => item.properties.reference === highlighted)) ||
        null,
    );
  return (
    <>
      {parcel && buildings.length > 0 && (
        <MapHoverSurface
          className="map-property-switch"
          selectionKey={isBuilding ? "building" : "parcel"}
          aria-label="Izvēlēties zemes vai ēkas datus"
        >
          <button
            aria-pressed={!isBuilding}
            onClick={() => onSelect(parcel.properties.reference)}
          >
            <LandPlot size={17} />
            <span>Zeme</span>
          </button>
          <button
            aria-pressed={isBuilding}
            onClick={() => onSelect(buildings[0].properties.reference)}
          >
            <House size={17} />
            <span>{buildingsLabel(context)}</span>
          </button>
        </MapHoverSurface>
      )}
      {isBuilding && buildings.length > 1 && (
        <Select
          label="Izvēlēties ēku"
          value={reference}
          options={buildings.map((item, index) => ({
            value: item.properties.reference,
            label: `Ēka ${index + 1} · ${item.properties.reference}`,
          }))}
          onValueChange={onSelect}
          onHighlight={outlineBuilding}
        />
      )}
    </>
  );
}

function CadastreMapSource({
  context,
  feature,
  profile,
}: {
  context: PropertyContext;
  feature: PropertyFeature;
  profile: CadastralProfile | undefined;
}) {
  const { geometryDate, sourceModified } = feature.properties;
  const preparedDates = new Set(
    profile?.sources.map((source) => source.preparedAt).filter(Boolean),
  );
  return (
    <MapInfoItem title="Zeme un ēkas · kadastra karte" order={30}>
      <p>
        Ēku saraksts rāda kadastra kartes objektus pie šīs zemes vienības. Tas
        neapliecina kopīgu īpašnieku vai viena īpašuma sastāvu.
      </p>
      {geometryDate && (
        <p>Ģeometrijas aktualizācija: {geometryDate.slice(0, 10)}.</p>
      )}
      {context.limited && (
        <p>Parādīta daļa ēku. Pilnu sastāvu pārbaudi avotā.</p>
      )}
      <SourceLine
        name={`${context.source.name} · kadastra karte`}
        url={context.source.url}
        licence="CC BY 4.0"
        dataDate={
          sourceModified ? formatDate(sourceModified.slice(0, 10)) : undefined
        }
      />
      {[...preparedDates].map((date) => (
        <p key={date}>Kadastra teksta dati sagatavoti: {formatDate(date)}.</p>
      ))}
    </MapInfoItem>
  );
}

/** Everything about the parcel or building at a point, section by section. */
export default function MapPropertyContext({
  point,
  preferParcel = false,
  onSelectionChange,
}: {
  point: { lng: number; lat: number };
  preferParcel?: boolean;
  onSelectionChange: (feature: PropertyFeature | null) => void;
}) {
  const {
    data: context,
    error,
    reference,
    setReference,
    feature,
  } = usePropertyAtPoint(point, preferParcel, onSelectionChange);
  const {
    kind,
    isBuilding,
    validReference,
    findings,
    profile,
    details,
    risks,
    place,
  } = usePropertyRegisters(feature, point);
  useEffect(() => {
    onSelectionChange(feature);
  }, [feature, onSelectionChange]);
  const mapFacts = usePropertyMapFacts(feature);

  if (!context)
    return (
      <>
        <p className="map-caption" role="status">
          {error ?? "Ielādē zemes un ēku datus…"}
        </p>
        {error && <PlaceAnalysisPanel point={point} compact />}
      </>
    );
  if (!feature) return <PlaceAnalysisPanel point={point} compact />;

  const p = feature.properties;
  const official = profile.data?.facts;
  const { floors, year, use, otherFacts } = buildingSummary(
    official,
    isBuilding ? mapFacts : null,
  );
  const comparableSales = marketKind(isBuilding, official);
  return (
    <section
      className={`map-property-context${isBuilding ? " map-property-building" : ""}`}
      aria-label="Zeme un ēkas"
    >
      <PropertySwitch
        context={context}
        reference={reference}
        isBuilding={isBuilding}
        onSelect={setReference}
      />
      <MapPropertyHeader
        reference={p.reference}
        isBuilding={isBuilding}
        official={official}
        mapAreaM2={p.areaM2}
        use={use}
        floors={floors}
        year={year}
        details={details.data}
      />
      {profile.loading && (
        <p className={ui.status} role="status">
          Ielādē kadastra raksturlielumus un vērtības…
        </p>
      )}
      {profile.error && (
        <p className={ui.status}>
          {profile.error}{" "}
          <button type="button" className={ui.more} onClick={profile.retry}>
            Mēģināt vēlreiz
          </button>
        </p>
      )}
      <MapPropertyValue
        profile={profile.data}
        details={details.data}
        reference={p.reference}
        onRetry={profile.retry}
      />
      <MapPropertyFindings
        findings={findings}
        checking={!place.finished || risks.loading || profile.loading}
        riskError={risks.error}
        onRetry={risks.retry}
        risks={risks.data}
        checks={place.checks}
        encumbranceShown={profile.data?.encumbrances.length ?? 0}
        encumbranceTotal={profile.data?.encumbranceCount ?? 0}
        encumbranceMissing={profile.data?.unavailable.includes("encumbrance")}
        onEncumbranceRetry={profile.retry}
      />
      {validReference && (
        <MapPropertyTrade
          key={`deals/${p.kind}/${p.reference}`}
          kind={kind}
          reference={p.reference}
          market={
            comparableSales && !profile.loading && !official?.notExisting
              ? {
                  lng: p.point.lng,
                  lat: p.point.lat,
                  kind: comparableSales,
                  useCode: isBuilding
                    ? official?.useCode
                    : singlePurposeCode(official),
                }
              : null
          }
        />
      )}
      <MapCadastralDetails
        state={details}
        isBuilding={isBuilding}
        facts={official}
        hasExtra={otherFacts.length > 0}
        extra={
          otherFacts.length > 0 ? (
            <Disclosure lead={false} quiet title="Citi ēkas raksturlielumi">
              <Rows
                rows={otherFacts.map((fact) => ({
                  label: fact.label,
                  value: fact.value,
                }))}
              />
            </Disclosure>
          ) : undefined
        }
      />
      {isBuilding && <MapBuildingEnergy designation={p.reference} />}
      <MapRigaPropertyFacts designation={p.reference} />
      {!isBuilding && validReference && (
        <MapForestStands
          key={`forest/${p.reference}`}
          reference={p.reference}
        />
      )}
      {validReference && (
        <MapPropertyConstruction
          key={`construction/${p.kind}/${p.reference}`}
          kind={kind}
          reference={p.reference}
        />
      )}
      <MapPropertyCompanies
        key={`${p.kind}/${p.reference}`}
        feature={feature}
      />
      <CadastreMapSource
        context={context}
        feature={feature}
        profile={profile.data}
      />
    </section>
  );
}
