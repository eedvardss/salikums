"use client";
import { useState } from "react";
import { Check, Copy } from "lucide-react";
import { formatDate } from "@shared/lib/map-format";
import {
  ownerSummary,
  wearLabel,
  type CadastralDetails,
} from "@shared/lib/map-cadastral-details";
import type { CadastralFacts } from "@shared/lib/map-cadastral-profile";
import { ui } from "@shared/components/map-property-ui";

const number = new Intl.NumberFormat("lv-LV", { maximumFractionDigits: 1 });

function CopyReference({ reference }: { reference: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <button
      type="button"
      className={ui.copy}
      aria-label={copied ? "Kadastra numurs nokopēts" : "Kopēt kadastra numuru"}
      title={copied ? "Nokopēts" : "Kopēt kadastra numuru"}
      onClick={() => {
        void navigator.clipboard
          ?.writeText(reference)
          .then(() => {
            setCopied(true);
            window.setTimeout(() => setCopied(false), 1600);
          })
          .catch(() => {});
      }}
    >
      {copied ? <Check size={15} /> : <Copy size={15} />}
    </button>
  );
}

/**
 * Header facts of the selected parcel or building: the cadastre number once (with a copy
 * button), the size, what it is used for, who owns it (person type only) and, for a
 * building, floors, year and wear group. Every other section leaves these out.
 */
export default function MapPropertyHeader({
  reference,
  isBuilding,
  official,
  mapAreaM2,
  use,
  floors,
  year,
  details,
}: {
  reference: string;
  isBuilding: boolean;
  official: CadastralFacts | undefined;
  mapAreaM2: number | null;
  /** The building's use, from the cadastre or the building facts. */
  use?: string;
  floors?: string | number;
  year?: string | number;
  details: CadastralDetails | undefined;
}) {
  const area = official?.areaM2 ?? mapAreaM2;
  const footprint =
    isBuilding && official?.areaM2 ? (official.footprintM2 ?? mapAreaM2) : null;
  const purposes = [...(official?.purposes ?? [])].sort(
    (a, b) => (b.areaM2 ?? 0) - (a.areaM2 ?? 0),
  );
  const owner = ownerSummary(details);
  const wear = details?.building ? wearLabel(details.building) : "";
  const [wearGroup, wearRange, ...wearText] = wear.split(" · ");
  return (
    <header className={ui.header} aria-label="Pamatdati">
      <div className={ui.idrow}>
        <span>{isBuilding ? "Ēka" : "Zemes vienība"}</span>
        <strong>{reference}</strong>
        <CopyReference reference={reference} />
      </div>
      <dl className={ui.grid}>
        {area != null && area > 0 && (
          <div className={ui.area}>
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
        {footprint != null && footprint > 0 && (
          <div>
            <dt>Apbūves laukums{official?.footprintM2 ? "" : " kartē"}</dt>
            <dd>{number.format(footprint)} m²</dd>
          </div>
        )}
        {isBuilding && use && (
          <div className={ui.full}>
            <dt>Lietošana</dt>
            <dd>{use}</dd>
          </div>
        )}
        {!isBuilding && purposes.length > 0 && (
          <div className={ui.full}>
            <dt>Lietošanas mērķis</dt>
            <dd>
              {purposes[0].name}
              {purposes.length > 1 && (
                <small>un vēl {purposes.length - 1} (skatīt zemāk)</small>
              )}
            </dd>
          </div>
        )}
        {isBuilding && floors != null && (
          <div>
            <dt>Virszemes stāvi</dt>
            <dd>{floors}</dd>
          </div>
        )}
        {isBuilding && year && (
          <div>
            <dt>
              {official?.useStartYear
                ? "Ekspluatācijā kopš"
                : "Būvniecības gads"}
            </dt>
            <dd>{year}</dd>
          </div>
        )}
        {isBuilding && wearGroup && (
          <div className={ui.full}>
            <dt>
              Nolietojums
              {details?.building?.wearDate &&
                ` · ${formatDate(details.building.wearDate)}`}
            </dt>
            <dd>
              {wearGroup}
              {wearRange ? ` · ${wearRange}` : ""}
              {wearText.length > 0 && <small>{wearText.join(" · ")}</small>}
            </dd>
          </div>
        )}
        {owner && (
          <div className={ui.full}>
            <dt>Īpašuma tiesības</dt>
            <dd>{owner}</dd>
          </div>
        )}
      </dl>
      {official?.notExisting && (
        <p className={ui.note}>Avotā būve atzīmēta kā neesoša.</p>
      )}
      {official?.preregistered && (
        <p className={ui.note}>Avotā būve ir pirmsreģistrēta.</p>
      )}
    </header>
  );
}
