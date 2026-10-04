"use client";
import { MapInfoItem } from "./map-info";

import { Fragment, useEffect, useState } from "react";

const SOURCE = "https://data.gov.lv/dati/dataset/bis_ygdi8jmgg-bneuijz7wiwq";

type Certificate = {
  documentNumber: string;
  documentType: string;
  sourceStatus: string;
  issuedAt: string;
  expiresAt: string;
  energyClass: string;
  assessmentType: string;
  heatingKwhM2Year: string;
  validity: "current" | "expired" | "notCurrent" | "unknown";
};
type Energy = {
  items: Certificate[];
  total: number;
  limited: boolean;
  modifiedAt: string;
};
type State = { designation: string; data?: Energy; error?: string };

function date(value: string) {
  const match = /^(\d{4})-(\d{2})-(\d{2})(?:$|T)/.exec(value);
  return match ? `${match[3]}.${match[2]}.${match[1]}.` : "Nav norādīts";
}

function parseResponse(value: unknown, designation: string): Energy {
  if (!value || typeof value !== "object") throw new Error("Invalid response");
  const body = value as Record<string, unknown>;
  if (
    body.designation !== designation ||
    !Array.isArray(body.items) ||
    body.items.length > 5
  )
    throw new Error("Invalid identity or records");
  const items: Certificate[] = body.items.map((item: unknown) => {
    if (!item || typeof item !== "object") throw new Error("Invalid record");
    const record = item as Record<string, unknown>;
    const text = (key: string) =>
      typeof record[key] === "string" ? record[key].slice(0, 250) : "";
    const validity = record.validity;
    if (
      !["current", "expired", "notCurrent", "unknown"].includes(
        String(validity),
      )
    )
      throw new Error("Invalid validity");
    return {
      documentNumber: text("documentNumber"),
      documentType: text("documentType"),
      sourceStatus: text("sourceStatus"),
      issuedAt: text("issuedAt"),
      expiresAt: text("expiresAt"),
      energyClass: text("energyClass"),
      assessmentType: text("assessmentType"),
      heatingKwhM2Year: text("heatingKwhM2Year"),
      validity: validity as Certificate["validity"],
    };
  });
  const source =
    body.source && typeof body.source === "object"
      ? (body.source as Record<string, unknown>)
      : {};
  return {
    items,
    total: typeof body.total === "number" ? body.total : items.length,
    limited: body.limited === true,
    modifiedAt: typeof source.modifiedAt === "string" ? source.modifiedAt : "",
  };
}

function CertificateFacts({ item }: { item: Certificate }) {
  const status = {
    current: "Spēkā",
    expired: "Termiņš beidzies",
    notCurrent: "Nav spēkā",
    unknown: "Derīgums nav apstiprināts",
  }[item.validity];
  const facts = [
    ["Energoefektivitātes klase", item.energyClass || "Nav norādīta"],
    ["Dokuments", item.documentType],
    ["Novērtējums", item.assessmentType],
    ["Derīgums", status],
    ["Izsniegts", date(item.issuedAt)],
    ["Derīgs līdz", date(item.expiresAt)],
    ["Apkure, kWh/m² gadā", item.heatingKwhM2Year],
    ["Numurs", item.documentNumber],
  ].filter(([, value]) => value);
  return (
    <dl className="map-object-facts">
      {facts.map(([label, value]) => (
        <Fragment key={label}>
          <dt>{label}</dt>
          <dd>{value}</dd>
        </Fragment>
      ))}
    </dl>
  );
}

/** Independent detail request: a slow certificate feed never blocks cadastral facts. */
export default function MapBuildingEnergy({
  designation,
}: {
  designation: string;
}) {
  const [state, setState] = useState<State>({ designation: "" });
  const [attempt, setAttempt] = useState(0);
  const validIdentity = /^\d{14}$/.test(designation);
  useEffect(() => {
    if (!validIdentity) return;
    const controller = new AbortController();
    setState({ designation });
    // Initial request can warm the bounded national certificate index once.
    const timeout = window.setTimeout(() => controller.abort(), 40_000);
    let active = true;
    fetch(`/api/v1/map/property-layers/building-energy/${designation}`, {
      signal: controller.signal,
    })
      .then(async (response) => {
        if (!response.ok) throw new Error("Certificate source unavailable");
        return parseResponse(await response.json(), designation);
      })
      .then((data) => {
        if (active) setState({ designation, data });
      })
      .catch(() => {
        if (active)
          setState({
            designation,
            error: "Energosertifikātu dati šobrīd nav pieejami.",
          });
      })
      .finally(() => window.clearTimeout(timeout));
    return () => {
      active = false;
      controller.abort();
      window.clearTimeout(timeout);
    };
  }, [designation, validIdentity, attempt]);
  if (!validIdentity) return null;
  // Suppress the prior building synchronously, even before the effect cleanup runs.
  const current = state.designation === designation ? state : { designation };
  const data = current.data;
  if (data && !data.items.length) return null;
  return (
    <details
      className="map-object-section map-property-energy"
      aria-label="Ēkas energoefektivitāte"
    >
      <summary>
        Energoefektivitāte
        {data?.items[0]?.energyClass && (
          <strong> · {data.items[0].energyClass}</strong>
        )}
        {data?.items[0]?.validity === "expired" && (
          <small> · termiņš beidzies</small>
        )}
      </summary>
      {!data && !current.error && (
        <p className="map-caption" role="status">
          Ielādē energosertifikātus…
        </p>
      )}
      {current.error && (
        <p className="map-caption" role="status">
          {current.error}{" "}
          <button
            type="button"
            className="map-source-link"
            onClick={() => setAttempt((value) => value + 1)}
          >
            Mēģināt vēlreiz
          </button>
        </p>
      )}
      {data &&
        (data.items.length ? (
          <>
            <CertificateFacts item={data.items[0]} />
            {data.items.length > 1 && (
              <details key={designation}>
                <summary className="map-source-link">
                  Citi novērtējumi ({data.items.length - 1})
                </summary>
                {data.items.slice(1).map((item, index) => (
                  <CertificateFacts
                    key={`${item.documentNumber}-${item.assessmentType}-${index}`}
                    item={item}
                  />
                ))}
              </details>
            )}
            {data.limited && (
              <p className="map-caption">
                Parādīti {data.items.length} no {data.total} jaunākajiem
                novērtējumiem.
              </p>
            )}
          </>
        ) : (
          <p className="map-caption">
            Avotā nav atrasts novērtējums ar šīs būves precīzo apzīmējumu. Tas
            neapliecina sertifikāta neesību.
          </p>
        ))}
      <MapInfoItem title="Energoefektivitāte · sertifikātu avots" order={80}>
        <p className="map-caption">
          <a
            className="map-source-link"
            href={SOURCE}
            target="_blank"
            rel="noreferrer"
          >
            BIS / BVKB · CC0 ↗
          </a>
          {data?.modifiedAt && <> · {date(data.modifiedAt)}</>}
        </p>
      </MapInfoItem>
    </details>
  );
}
