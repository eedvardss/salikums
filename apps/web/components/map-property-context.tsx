"use client";
import { useEffect, useMemo, useState } from "react";
import { House, LandPlot } from "lucide-react";
import {
  fetchPropertyContext,
  fetchPropertyFacts,
  type PropertyContext,
  type PropertyFeature,
} from "@/lib/map-property-context";
import { buildingFacts } from "@/lib/map-property";
import { useCadastralProfile } from "@/lib/map-cadastral-profile";
import { useCadastralDetails } from "@/lib/map-cadastral-details";
import { buildFindings, CADASTRE_SOURCE } from "@/lib/map-property-findings";
import { usePlaceChecks, usePropertyRisks } from "@/lib/use-property-checks";
import { formatDate } from "@/lib/map-format";
import { showHoverShape } from "@/lib/map-hover-point";
import MapHoverSurface from "./map-hover-surface";
import { MapInfoItem } from "./map-info";
import MapBuildingEnergy from "./map-building-energy";
import MapRigaPropertyFacts from "./map-riga-property-facts";
import MapCadastralDetails from "./map-cadastral-details";
import MapPropertyTrade from "./map-property-trade";
import MapPropertyConstruction from "./map-property-construction";
import MapPropertyHeader from "./map-property-header";
import MapPropertyFindings from "./map-property-findings";
import MapPropertyValue from "./map-property-value";
import Select from "./select";
import MapPropertyCompanies from "./map-property-companies";
import PlaceAnalysisPanel from "./place-analysis";
import MapForestStands from "./map-forest-stands";
import { Disclosure, Rows, SourceLine, ui } from "./map-property-ui";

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
  const kind = isBuilding ? "building" : "parcel";
  const profile = useCadastralProfile(
    kind,
    feature?.properties.reference ?? "",
  );
  const details = useCadastralDetails(
    kind,
    feature?.properties.reference ?? "",
  );
  const validReference = (isBuilding ? /^\d{14}$/ : /^\d{11}$/).test(
    feature?.properties.reference ?? "",
  );
  const checkPoint = feature?.properties.point ?? point;
  const risks = usePropertyRisks(
    checkPoint,
    kind,
    feature?.properties.reference ?? "",
    validReference,
  );
  const place = usePlaceChecks(checkPoint);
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
  const preparedAt = profile.data?.sources.find(
    (s) => s.preparedAt,
  )?.preparedAt;
  const encumbranceSource = useMemo(
    () => ({ ...CADASTRE_SOURCE, date: preparedAt ?? null }),
    [preparedAt],
  );
  const findings = useMemo(
    () =>
      buildFindings({
        encumbrances: profile.data?.encumbrances ?? null,
        encumbranceSource,
        risks: risks.data ?? null,
        checks: place.checks,
        marks: details.data?.marks,
        flags: {
          unauthorised: details.data?.building?.unauthorised,
          notForLandBook: details.data?.building?.notForLandBook,
        },
      }),
    [
      profile.data?.encumbrances,
      encumbranceSource,
      risks.data,
      place.checks,
      details.data?.marks,
      details.data?.building?.unauthorised,
      details.data?.building?.notForLandBook,
    ],
  );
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
          onHighlight={(value) =>
            showHoverShape(
              (value &&
                value !== reference &&
                data.buildings.find(
                  (item) => item.properties.reference === value,
                )) ||
                null,
            )
          }
        />
      )}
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
            marketKind && !profile.loading && !official?.notExisting
              ? {
                  lng: p.point.lng,
                  lat: p.point.lat,
                  kind: marketKind,
                  useCode: isBuilding ? official?.useCode : landUseCode,
                }
              : null
          }
        />
      )}
      <MapCadastralDetails
        state={details}
        isBuilding={isBuilding}
        facts={official}
        hasExtra={moreFacts.length > 0}
        extra={
          moreFacts.length > 0 ? (
            <Disclosure lead={false} quiet title="Citi ēkas raksturlielumi">
              <Rows
                rows={moreFacts.map((fact) => ({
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
      <MapInfoItem title="Zeme un ēkas · kadastra karte" order={30}>
        <p>
          Ēku saraksts rāda kadastra kartes objektus pie šīs zemes vienības. Tas
          neapliecina kopīgu īpašnieku vai viena īpašuma sastāvu.
        </p>
        {p.geometryDate && (
          <p>Ģeometrijas aktualizācija: {p.geometryDate.slice(0, 10)}.</p>
        )}
        {data.limited && (
          <p>Parādīta daļa ēku. Pilnu sastāvu pārbaudi avotā.</p>
        )}
        <SourceLine
          name={`${data.source.name} · kadastra karte`}
          url={data.source.url}
          licence="CC BY 4.0"
          dataDate={
            p.sourceModified
              ? formatDate(p.sourceModified.slice(0, 10))
              : undefined
          }
        />
        {[
          ...new Set(
            profile.data?.sources
              .map((source) => source.preparedAt)
              .filter(Boolean),
          ),
        ].map((date) => (
          <p key={date}>Kadastra teksta dati sagatavoti: {formatDate(date)}.</p>
        ))}
      </MapInfoItem>
    </section>
  );
}
