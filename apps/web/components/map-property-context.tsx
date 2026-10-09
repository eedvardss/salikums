"use client";
import { useEffect, useState } from "react";
import { House, LandPlot } from "lucide-react";
import {
  fetchPropertyContext,
  fetchPropertyFacts,
  type PropertyContext,
  type PropertyFeature,
} from "@/lib/map-property-context";
import { buildingFacts } from "@/lib/map-property";
import { useCadastralProfile } from "@/lib/map-cadastral-profile";
import MapHoverSurface from "./map-hover-surface";
import { MapInfoItem } from "./map-info";
import MapBuildingEnergy from "./map-building-energy";
import MapRigaPropertyFacts from "./map-riga-property-facts";
import MapCadastralValues from "./map-cadastral-values";
import MapCadastralEncumbrances from "./map-cadastral-encumbrances";
import MapCadastralDetails, { MapCadastralTax } from "./map-cadastral-details";
import { useCadastralDetails } from "@/lib/map-cadastral-details";
import MapMarketContext from "./map-market-context";
import MapPropertyDeals from "./map-property-deals";
import MapPropertyConstruction from "./map-property-construction";
import Select from "./select";
import MapPropertyCompanies from "./map-property-companies";
import PlaceAnalysisPanel from "./place-analysis";
import MapPropertyRisks from "./map-property-risks";
import MapForestStands from "./map-forest-stands";

const number = new Intl.NumberFormat("lv-LV", { maximumFractionDigits: 1 });
export default function MapPropertyContext({
  point,
  preferParcel = false,
  onSelectionChange,
}: {
  point: { lng: number; lat: number };
  preferParcel?: boolean;
  onSelectionChange: (feature: PropertyFeature | null) => void;
}) {
  const key = `${point.lng.toFixed(7)},${point.lat.toFixed(7)}`;
  const [state, setState] = useState<{
    key: string;
    data?: PropertyContext;
    error?: string;
  }>({ key });
  const [reference, setReference] = useState("");
  const [enrichment, setEnrichment] = useState<{
    reference: string;
    facts: Record<string, unknown> | null;
  } | null>(null);
  useEffect(() => {
    const abort = new AbortController();
    setState({ key });
    setReference("");
    onSelectionChange(null);
    fetchPropertyContext(
      point,
      AbortSignal.any([abort.signal, AbortSignal.timeout(10_000)]),
    )
      .then((data) => {
        if (!abort.signal.aborted) {
          setState({ key, data });
          setReference(
            (preferParcel
              ? data.parcel?.properties.reference
              : data.hit?.reference) ??
              data.parcel?.properties.reference ??
              data.buildings[0]?.properties.reference ??
              "",
          );
        }
      })
      .catch(() => {
        if (!abort.signal.aborted)
          setState({
            key,
            error: "Kadastra objektus pašlaik neizdevās ielādēt.",
          });
      });
    return () => {
      abort.abort();
      onSelectionChange(null);
    };
    // Only coordinates, not the parent-created object, identify this request.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, preferParcel, onSelectionChange]);
  const data = state.key === key ? state.data : undefined;
  const feature =
    data?.parcel?.properties.reference === reference
      ? data.parcel
      : (data?.buildings.find(
          (item) => item.properties.reference === reference,
        ) ?? null);
  const isBuilding = feature?.properties.kind === "buildings";
  const profile = useCadastralProfile(
    isBuilding ? "building" : "parcel",
    feature?.properties.reference ?? "",
  );
  const details = useCadastralDetails(
    isBuilding ? "building" : "parcel",
    feature?.properties.reference ?? "",
  );
  useEffect(() => {
    onSelectionChange(feature);
  }, [feature, onSelectionChange]);
  useEffect(() => {
    setEnrichment(null);
    if (!feature) return;
    const abort = new AbortController();
    fetchPropertyFacts(
      feature,
      AbortSignal.any([abort.signal, AbortSignal.timeout(12_000)]),
    )
      .then((facts) => {
        if (!abort.signal.aborted)
          setEnrichment({ reference: feature.properties.reference, facts });
      })
      .catch(() => {});
    return () => abort.abort();
  }, [feature]);
  if (!data)
    return (
      <>
        <p className="map-caption" role="status">
          {state.key === key && state.error
            ? state.error
            : "Ielādē zemes un ēku datus…"}
        </p>
        {state.key === key && state.error && (
          <PlaceAnalysisPanel point={point} compact />
        )}
      </>
    );
  if (!feature) return <PlaceAnalysisPanel point={point} compact />;
  const p = feature.properties;
  const official = profile.data?.facts;
  const facts = enrichment?.reference === p.reference ? enrichment.facts : null;
  const factRows =
    isBuilding && facts
      ? buildingFacts(facts).filter(
          (fact) =>
            !(official?.floors != null && fact.label === "Virszemes stāvi") &&
            !(official?.use && fact.label === "Lietojums") &&
            !(official?.useStartYear && fact.label === "Būvniecības gads"),
        )
      : [];
  const floors =
    official?.floors ??
    factRows.find((fact) => fact.label === "Virszemes stāvi")?.value;
  const year =
    official?.useStartYear ??
    factRows.find((fact) => fact.label === "Būvniecības gads")?.value;
  const use =
    official?.use ?? factRows.find((fact) => fact.label === "Lietojums")?.value;
  const moreFacts = factRows.filter(
    (fact) =>
      !["Virszemes stāvi", "Būvniecības gads", "Lietojums"].includes(
        fact.label,
      ),
  );
  const area = official?.areaM2 ?? p.areaM2;
  const footprint =
    isBuilding && official?.areaM2 ? (official.footprintM2 ?? p.areaM2) : null;
  const purposes = official?.purposes ?? [];
  const landUseCode =
    new Set(purposes.map((item) => item.code)).size === 1
      ? purposes[0].code
      : "";
  const marketKind = !isBuilding
    ? "land"
    : official?.useCode === "1110"
      ? "house"
      : official?.useCode === "1122"
        ? "apartment"
        : null;
  return (
    <section
      className={`map-property-context${isBuilding ? " map-property-building" : ""}`}
      aria-label="Zeme un ēkas"
    >
      {data.parcel && data.buildings.length > 0 && (
        <MapHoverSurface
          className="map-property-switch"
          selectionKey={isBuilding ? "building" : "parcel"}
          aria-label="Izvēlēties zemes vai ēkas datus"
        >
          <button
            aria-pressed={!isBuilding}
            onClick={() => setReference(data.parcel!.properties.reference)}
          >
            <LandPlot size={17} />
            <span>Zeme</span>
          </button>
          <button
            aria-pressed={isBuilding}
            onClick={() => setReference(data.buildings[0].properties.reference)}
          >
            <House size={17} />
            <span>
              {data.buildings.length === 1
                ? "Ēka"
                : `Ēkas · ${data.buildings.length}${data.limited ? "+" : ""}`}
            </span>
          </button>
        </MapHoverSurface>
      )}
      {isBuilding && data.buildings.length > 1 && (
        <Select
          label="Izvēlēties ēku"
          value={reference}
          options={data.buildings.map((item, index) => ({
            value: item.properties.reference,
            label: `Ēka ${index + 1} · ${item.properties.reference}`,
          }))}
          onValueChange={setReference}
        />
      )}
      <header className="map-property-heading">
        <span className="map-eyebrow">
          {isBuilding ? "Ēka" : "Zemes vienība"}
        </span>
        <strong>{p.reference}</strong>
      </header>
      {use && <p className="map-property-use">{use}</p>}
      <dl className="map-property-facts">
        {area != null && area > 0 && (
          <div className="map-property-area">
            <dt>
              {official?.areaM2
                ? isBuilding
                  ? "Ēkas kopējā platība"
                  : "Zemes platība"
                : isBuilding
                  ? "Apbūves laukums kartē"
                  : "Zemes platība kartē"}
            </dt>
            <dd>
              {number.format(area)} <small>m²</small>
            </dd>
          </div>
        )}
        {floors != null && (
          <div>
            <dt>Virszemes stāvi</dt>
            <dd>{floors}</dd>
          </div>
        )}
        {footprint != null && footprint > 0 && (
          <div>
            <dt>Apbūves laukums{official?.footprintM2 ? "" : " kartē"}</dt>
            <dd>{number.format(footprint)} m²</dd>
          </div>
        )}
        {year && (
          <div>
            <dt>
              {official?.useStartYear
                ? "Ekspluatācijā kopš"
                : "Būvniecības gads"}
            </dt>
            <dd>{year}</dd>
          </div>
        )}
      </dl>
      {official?.notExisting && (
        <p className="map-caption">Avotā būve atzīmēta kā neesoša.</p>
      )}
      {official?.preregistered && (
        <p className="map-caption">Avotā būve ir pirmsreģistrēta.</p>
      )}
      {profile.loading && (
        <p className="map-caption" role="status">
          Ielādē kadastra raksturlielumus un vērtības…
        </p>
      )}
      {profile.error && (
        <p className="map-caption">
          {profile.error}{" "}
          <button
            type="button"
            className="map-source-link"
            onClick={profile.retry}
          >
            Mēģināt vēlreiz
          </button>
        </p>
      )}
      <MapCadastralDetails state={details} />
      {(isBuilding ? /^\d{14}$/ : /^\d{11}$/).test(p.reference) && (
        <MapPropertyRisks
          key={`risks/${p.kind}/${p.reference}`}
          point={p.point}
          kind={isBuilding ? "building" : "parcel"}
          reference={p.reference}
        />
      )}
      <PlaceAnalysisPanel point={p.point} compact hidePropertyFacts condensed />
      {profile.data && <MapCadastralEncumbrances profile={profile.data} />}
      <MapPropertyCompanies
        key={`${p.kind}/${p.reference}`}
        feature={feature}
      />
      {profile.data && <MapCadastralValues profile={profile.data} />}
      {!isBuilding && /^\d{11}$/.test(p.reference) && (
        <MapForestStands
          key={`forest/${p.reference}`}
          reference={p.reference}
        />
      )}
      <MapCadastralTax details={details.data} />
      {!isBuilding && purposes.length > 0 && (
        <details className="map-property-provenance">
          <summary>Lietošanas mērķi · {purposes.length}</summary>
          <dl className="map-property-facts">
            {!isBuilding &&
              purposes.map((purpose) => (
                <div key={purpose.code} className="map-property-wide">
                  <dt>Lietošanas mērķis · {purpose.code}</dt>
                  <dd>{purpose.name}</dd>
                </div>
              ))}
          </dl>
        </details>
      )}
      {(isBuilding ? /^\d{14}$/ : /^\d{11}$/).test(p.reference) && (
        <MapPropertyDeals
          key={`deals/${p.kind}/${p.reference}`}
          kind={isBuilding ? "building" : "parcel"}
          reference={p.reference}
        />
      )}
      {(isBuilding ? /^\d{14}$/ : /^\d{11}$/).test(p.reference) && (
        <MapPropertyConstruction
          key={`construction/${p.kind}/${p.reference}`}
          kind={isBuilding ? "building" : "parcel"}
          reference={p.reference}
        />
      )}
      {marketKind && !profile.loading && !official?.notExisting && (
        <MapMarketContext
          lng={p.point.lng}
          lat={p.point.lat}
          kind={marketKind}
          useCode={isBuilding ? official?.useCode : landUseCode}
        />
      )}
      {moreFacts.length > 0 && (
        <details className="map-property-provenance">
          <summary>Papildu ēkas raksturlielumi</summary>
          <dl className="map-property-facts">
            {moreFacts.map((fact) => (
              <div key={fact.label}>
                <dt>{fact.label}</dt>
                <dd>{fact.value}</dd>
              </div>
            ))}
          </dl>
        </details>
      )}
      {isBuilding && <MapBuildingEnergy designation={p.reference} />}
      <MapRigaPropertyFacts designation={p.reference} />
      <MapInfoItem title="Zeme un ēkas · kadastra dati" order={10}>
        <p>
          Ēku saraksts rāda kadastra kartes objektus pie šīs zemes vienības. Tas
          neapliecina kopīgu īpašnieku vai viena īpašuma sastāvu.
        </p>
        {[
          ...new Set(
            profile.data?.sources
              .map((source) => source.preparedAt)
              .filter(Boolean),
          ),
        ].map((date) => (
          <p key={date}>Kadastra teksta dati sagatavoti: {date}.</p>
        ))}
        {p.geometryDate && (
          <p>Ģeometrijas aktualizācija: {p.geometryDate.slice(0, 10)}.</p>
        )}
        {p.sourceModified && (
          <p>Datu kopas versija: {p.sourceModified.slice(0, 10)}.</p>
        )}
        {data.limited && (
          <p>Parādīta daļa ēku. Pilnu sastāvu pārbaudi avotā.</p>
        )}
        <a href={data.source.url} target="_blank" rel="noreferrer">
          VZD · CC BY 4.0 ↗
        </a>
      </MapInfoItem>
    </section>
  );
}
