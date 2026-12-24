"use client";
import { Building2, LandPlot } from "lucide-react";
import type { ReactNode } from "react";
import { MapInfoItem } from "./map-info";
import {
  AREA_LABELS,
  SUB_AREAS,
  floorLabel,
  ownerLabel,
  personLabel,
  premisesLabel,
  type CadastralDetails,
  type useCadastralDetails,
} from "@shared/lib/map-cadastral-details";
import type { CadastralFacts } from "@shared/lib/map-cadastral-profile";
import { formatDate } from "@shared/lib/map-format";
import {
  Disclosure,
  PropertySection,
  Rows,
  SourceLine,
  ui,
} from "./map-property-ui";

const SOURCE =
  "https://data.gov.lv/dati/dataset/kadastra-informacijas-sistemas-atvertie-dati";
const number = new Intl.NumberFormat("lv-LV", { maximumFractionDigits: 1 });

function Premises({ details }: { details: CadastralDetails }) {
  const groups = details.premiseGroups;
  return (
    <Disclosure
      lead={false}
      quiet
      title={`Telpu grupas · ${groups.length}${details.premiseGroupsLimited ? "+" : ""}`}
    >
      <Rows
        rows={groups.map((group) => ({
          label: (
            <>
              {[
                group.name,
                floorLabel(group.floor),
                group.premises != null && premisesLabel(group.premises),
              ]
                .filter(Boolean)
                .join(" · ")}
              <small>
                {group.reference}
                {group.use && ` · ${group.use}`}
              </small>
            </>
          ),
          value:
            group.areaM2 != null ? `${number.format(group.areaM2)} m²` : "",
        }))}
      />
    </Disclosure>
  );
}

/** Ownership of the property as the register gives it: person types, never names. */
function Ownership({ details }: { details: CadastralDetails }) {
  const o = details.ownership;
  if (!o || (!o.properties.length && !o.flats.length && !o.building.length))
    return null;
  return (
    <Disclosure lead={false} quiet title="Īpašuma tiesības · detaļas">
      <Rows
        rows={[
          ...o.properties.map((p) => ({
            label: (
              <>
                {p.kind}
                <small>
                  {p.reference}
                  {p.division && ` · ${p.division}`}
                </small>
              </>
            ),
            value: p.owners.length ? ownerLabel(p.owners) : "",
          })),
          ...o.flats.map((group) => ({
            label: `${
              group.kind === "Dzīvokļa īpašums"
                ? "Dzīvokļa īpašumi"
                : group.kind
            } · ${group.count}`,
            value: [
              ...Object.entries(group.persons).map(
                ([person, count]) => `${personLabel(person, count)} ${count}`,
              ),
              group.mixed > 0 && `ar dažādu veidu īpašniekiem ${group.mixed}`,
              group.unknown > 0 && `bez ziņām ${group.unknown}`,
            ]
              .filter(Boolean)
              .join(" · "),
          })),
          ...(o.building.length
            ? [{ label: "Būve", value: ownerLabel(o.building) }]
            : []),
        ]}
      />
    </Disclosure>
  );
}

/**
 * "Ēkas dati" / "Zemes dati": what the cadastre holds beyond the header facts — building
 * type, volume and areas, structure, premises, owners in detail, land-use purposes — plus
 * whatever the parent hands in (extra building facts, energy certificate, GEO RĪGA records).
 */
export default function MapCadastralDetails({
  state,
  isBuilding,
  facts,
  extra,
  hasExtra,
}: {
  state: ReturnType<typeof useCadastralDetails>;
  isBuilding: boolean;
  facts: CadastralFacts | undefined;
  extra?: ReactNode;
  hasExtra?: boolean;
}) {
  const details = state.data;
  const b = details?.building;
  const purposes = !isBuilding ? (facts?.purposes ?? []) : [];
  const areas = b ? AREA_LABELS.filter(([key]) => b.areas?.[key] != null) : [];
  const rows = b
    ? [
        ...(b.kindName
          ? [{ label: "Būves tips", value: b.kindName, wide: true }]
          : []),
        ...(b.volumeM3 != null
          ? [{ label: "Būvtilpums", value: `${number.format(b.volumeM3)} m³` }]
          : []),
        ...areas.map(([key, label]) => ({
          label,
          value: `${number.format(b.areas![key]!)} m²`,
          sub: SUB_AREAS.has(key),
        })),
      ]
    : [];
  const hasData =
    rows.length > 0 ||
    !!b?.elements?.length ||
    !!b?.improvements?.length ||
    !!details?.premiseGroups.length ||
    !!details?.ownership ||
    purposes.length > 1 ||
    hasExtra;
  if (!state.loading && !state.error && !hasData) return null;
  const date = details?.sources.find((s) => s.preparedAt)?.preparedAt;
  return (
    <PropertySection
      icon={isBuilding ? Building2 : LandPlot}
      title={isBuilding ? "Ēkas dati" : "Zemes dati"}
    >
      {state.loading && (
        <p className={ui.status} role="status">
          Ielādē ēkas un īpašuma datus…
        </p>
      )}
      {state.error && (
        <p className={ui.status}>
          {state.error}{" "}
          <button type="button" className={ui.more} onClick={state.retry}>
            Mēģināt vēlreiz
          </button>
        </p>
      )}
      <Rows rows={rows} />
      {b?.elements && b.elements.length > 0 && (
        <Disclosure
          lead={false}
          quiet
          title={`Konstruktīvie elementi · ${b.elements.length}`}
        >
          <Rows
            rows={b.elements.map((element) => ({
              label: (
                <>
                  {element.name}
                  <small>{element.materials.join("; ")}</small>
                </>
              ),
              value: element.year ?? "",
            }))}
          />
        </Disclosure>
      )}
      {b?.improvements && b.improvements.length > 0 && (
        <Disclosure
          lead={false}
          quiet
          title={`Labiekārtojumi · ${b.improvements.length}`}
        >
          <ul className={ui.sublist}>
            {b.improvements.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </Disclosure>
      )}
      {details && details.premiseGroups.length > 0 && (
        <Premises details={details} />
      )}
      {purposes.length > 1 && (
        <Disclosure
          lead={false}
          quiet
          title={`Lietošanas mērķi · ${purposes.length}`}
        >
          <Rows
            rows={purposes.map((purpose) => ({
              label: (
                <>
                  {purpose.name}
                  <small>{purpose.code}</small>
                </>
              ),
              value:
                purpose.areaM2 != null
                  ? `${number.format(purpose.areaM2)} m²`
                  : "",
            }))}
          />
        </Disclosure>
      )}
      {details && <Ownership details={details} />}
      {extra}
      {details && details.unavailable.length > 0 && (
        <p className={ui.status}>
          Daļa ēkas un īpašuma datu šobrīd nav pieejama.{" "}
          <button type="button" className={ui.more} onClick={state.retry}>
            Mēģināt vēlreiz
          </button>
        </p>
      )}
      <MapInfoItem
        title="Zeme un ēka · kadastra dati"
        order={18}
        anchor="cadastre"
      >
        <p>
          Nolietojuma grupas V1–V5 un procentu robežas: Kadastrālās vērtēšanas
          noteikumu (MK 18.02.2020. Nr. 103) 6. pielikums. Nolietojumu nosaka
          kadastrālajā uzmērīšanā vai apsekošanā; tas var neatspoguļot vēlākus
          remontus.
        </p>
        <p>
          Īpašniekiem avotā ir tikai tiesību statuss un personas veids (fiziska,
          juridiska, valsts, pašvaldība). Vārdi, kodi un kopīpašnieku daļas
          netiek publicēti un netiek rādīti.
        </p>
        {purposes.length > 0 && (
          <p>
            Lietošanas mērķi (NĪLM klasifikators):{" "}
            {purposes.map((p) => `${p.code} ${p.name}`).join("; ")}.
          </p>
        )}
        <SourceLine
          name="VZD kadastra atvērtie dati"
          url={SOURCE}
          licence="CC BY 4.0"
          dataDate={date ? formatDate(date) : undefined}
        />
      </MapInfoItem>
    </PropertySection>
  );
}
