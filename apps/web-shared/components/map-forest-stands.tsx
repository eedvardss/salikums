"use client";
import { Trees } from "lucide-react";
import { useEffect, useState } from "react";
import { MapInfoItem } from "./map-info";
import { formatDate } from "@shared/lib/map-format";
import {
  fellingText,
  parseForestParcel,
  standLabel,
  type ForestParcel,
  type ForestStand,
} from "@shared/lib/map-forest-stands";
import styles from "@design/map-forest-stands.module.css";
import { Disclosure, PropertySection, SourceLine, ui } from "./map-property-ui";

const ha = new Intl.NumberFormat("lv-LV", { maximumFractionDigits: 2 });
const m3 = new Intl.NumberFormat("lv-LV", { maximumFractionDigits: 0 });
const percent = (share: number) =>
  share > 0 && share < 0.01 ? "<1 %" : `${Math.round(share * 100)} %`;
const SHOWN = 8;

function Stand({ stand }: { stand: ForestStand }) {
  if (!stand.isStand)
    return (
      <li className={styles.stand}>
        <b>{standLabel(stand)}</b>
        <span>
          {stand.category}
          {stand.areaHa ? ` · ${ha.format(stand.areaHa)} ha` : ""}
        </span>
      </li>
    );
  const main = stand.species![0];
  return (
    <li className={styles.stand} data-felling={stand.fellingStatus ?? "none"}>
      <b>{standLabel(stand)}</b>
      <span>
        {ha.format(stand.forestHa ?? 0)} ha ·{" "}
        {stand.m3PerHa
          ? `${m3.format(stand.m3PerHa)} m³/ha · ${m3.format(stand.m3Total!)} m³`
          : "krāja nav aprēķināma (reģistrā nav šķērslaukuma)"}
      </span>
      <span>
        {stand
          .species!.map(
            (s) => `${s.name}${s.share ? ` ${percent(s.share)}` : ""}`,
          )
          .join(", ")}
      </span>
      <span>
        {main.name}: {Math.round(stand.ageNow!)} g. (reģistrā {main.age} g.
        {stand.inventoryYear ? `, ${stand.inventoryYear}. g.` : ""}) ·{" "}
        {main.height} m · Ø {main.diameter} cm
      </span>
      <em>{fellingText(stand)}</em>
      {stand.restriction && <em>{stand.restriction}</em>}
    </li>
  );
}

/**
 * Forest detail for a rural parcel from the VMD forest register (CC0). Renders
 * nothing when the register holds no stands for the parcel.
 */
export default function MapForestStands({ reference }: { reference: string }) {
  const [state, setState] = useState<{
    reference: string;
    data?: ForestParcel;
  }>({ reference: "" });
  const [all, setAll] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    setAll(false);
    fetch(`/api/v1/map/forest-stands/parcel/${reference}`, {
      signal: AbortSignal.any([controller.signal, AbortSignal.timeout(10_000)]),
    })
      .then(async (response) => {
        if (!response.ok) throw new Error("Forest unavailable");
        return parseForestParcel(await response.json(), reference);
      })
      .then((data) => {
        if (!controller.signal.aborted) setState({ reference, data });
      })
      .catch(() => {
        if (!controller.signal.aborted) setState({ reference });
      });
    return () => controller.abort();
  }, [reference]);
  const data = state.reference === reference ? state.data : undefined;
  const summary = data?.summary;
  if (!data?.covered || !summary || !summary.standCount) return null;
  const peak = Math.max(...summary.ageClasses.map((c) => c.ha), 0.01);
  const years = data.inventoryYears;
  const stands = all ? data.stands : data.stands.slice(0, SHOWN);
  return (
    <PropertySection
      icon={Trees}
      title="Mežs"
      label="Meža dati"
      aside={`${ha.format(summary.forestHa)} ha · ≈ ${m3.format(summary.m3Total)} m³`}
    >
      <div className={styles.shares} role="img" aria-label="Sugu īpatsvars">
        {summary.species.map((s, i) => (
          <i
            key={s.name}
            style={{ flexGrow: s.share }}
            data-tone={Math.min(i, 5)}
          />
        ))}
      </div>
      <ul className={styles.legend}>
        {summary.species.slice(0, 6).map((s, i) => (
          <li key={s.name} data-tone={Math.min(i, 5)}>
            {s.name} {percent(s.share)}
          </li>
        ))}
      </ul>
      <p className={ui.sub3}>Vecuma klases, ha</p>
      <ul className={styles.ages}>
        {summary.ageClasses.map((c) => (
          <li key={c.label}>
            <span>{c.label} g.</span>
            <i style={{ width: `${(c.ha / peak) * 100}%` }} />
            <b>{c.ha ? ha.format(c.ha) : "–"}</b>
          </li>
        ))}
      </ul>
      <p className={styles.ready}>
        <strong>{ha.format(summary.readyHa)} ha</strong> sasniegts galvenās
        cirtes vecums
        {summary.dependsHa > 0 &&
          `; vēl ${ha.format(summary.dependsHa)} ha — atkarībā no bonitātes`}
        .
      </p>
      {summary.otherLand.length > 0 && (
        <p className={styles.note}>
          Bez mežaudzes:{" "}
          {summary.otherLand
            .map((o) => `${o.name.toLowerCase()} ${ha.format(o.ha)} ha`)
            .join(", ")}
          .
        </p>
      )}
      <Disclosure lead={false} quiet title={`Nogabali · ${data.recordCount}`}>
        <ul className={styles.stands}>
          {stands.map((stand) => (
            <Stand key={stand.id} stand={stand} />
          ))}
        </ul>
        {!all && data.stands.length > SHOWN && (
          <button
            type="button"
            className={styles.all}
            onClick={() => setAll(true)}
          >
            Rādīt visus ({data.stands.length}
            {data.recordCount > data.stands.length
              ? ` no ${data.recordCount}`
              : ""}
            )
          </button>
        )}
      </Disclosure>
      <MapInfoItem title="Mežs · avots un aprēķins" order={20} anchor="forest">
        <p>
          Koksne bieži tiek pārdota atsevišķi no zemes, tāpēc darījumu cenas var
          neatspoguļot mežaudzes vērtību.
        </p>
        <p>
          VMD Meža valsts reģistra nogabali
          {years.length ? `, inventarizācija ${years[0]}.–${years[1]}. g.` : ""}
          {data.source.updated &&
            `; datu kopa atjaunināta ${formatDate(data.source.updated)}`}
          . Vecums pārrēķināts uz šo gadu (reģistra vecums + gadi kopš
          inventarizācijas); nogabals kopš tā laika var būt izcirsts.
        </p>
        <p>{data.note}</p>
        <p>
          Cirtes vecums: zemākais galvenās cirtes vecums pēc valdošās sugas (
          <a href={data.source.law.url} target="_blank" rel="noreferrer">
            {data.source.law.name} ↗
          </a>
          ); bonitāte reģistra atvērtajos datos nav, tāpēc zemākais un
          augstākais vecums pa bonitātēm tiek parādīts atsevišķi. Cirte pēc
          caurmēra:{" "}
          <a href={data.source.regulation.url} target="_blank" rel="noreferrer">
            {data.source.regulation.name} ↗
          </a>{" "}
          (netiek vērtēta).
        </p>
        <SourceLine
          name={data.source.name}
          url={data.source.url}
          licence={data.source.licence}
          publishedDate={
            data.source.updated ? formatDate(data.source.updated) : undefined
          }
          dataDate={years.length ? `${years[0]}.–${years[1]}. g.` : undefined}
        />
      </MapInfoItem>
    </PropertySection>
  );
}
