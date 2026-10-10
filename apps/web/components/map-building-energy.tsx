"use client";
import { Zap } from "lucide-react";
import { MapInfoItem } from "./map-info";

import { useEffect, useState } from "react";
import {
  Disclosure,
  PropertySection,
  Rows,
  SourceLine,
  ui,
} from "./map-property-ui";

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
  return <Rows rows={facts.map(([label, value]) => ({ label, value }))} />;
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
  if (!data && !current.error) return null;
  if (data && !data.items.length) return null;
  const latest = data?.items[0];
  return (
    <PropertySection
      icon={Zap}
      title="Energoefektivitāte"
      label="Ēkas energoefektivitāte"
      aside={
        latest?.energyClass
          ? `${latest.energyClass}${latest.validity === "expired" ? " · termiņš beidzies" : ""}`
          : undefined
      }
    >
      {current.error && (
        <p className={ui.status} role="status">
          {current.error}{" "}
          <button
            type="button"
            className={ui.more}
            onClick={() => setAttempt((value) => value + 1)}
          >
            Mēģināt vēlreiz
          </button>
        </p>
      )}
      {data && latest && (
        <>
          <CertificateFacts item={latest} />
          {data.items.length > 1 && (
            <Disclosure
              lead={false}
              quiet
              title={`Citi novērtējumi · ${data.items.length - 1}`}
            >
              {data.items.slice(1).map((item, index) => (
                <CertificateFacts
                  key={`${item.documentNumber}-${item.assessmentType}-${index}`}
                  item={item}
                />
              ))}
            </Disclosure>
          )}
          {data.limited && (
            <p className={ui.note}>
              Parādīti {data.items.length} no {data.total} jaunākajiem
              novērtējumiem.
            </p>
          )}
        </>
      )}
      <MapInfoItem
        title="Energoefektivitāte · sertifikātu avots"
        order={26}
        anchor="energy"
      >
        <SourceLine
          name="BIS / BVKB · energosertifikāti"
          url={SOURCE}
          licence="CC0"
          publishedDate={data?.modifiedAt ? date(data.modifiedAt) : undefined}
        />
        <p>
          Avotā meklēts novērtējums ar šīs būves precīzo apzīmējumu. Tas
          neapliecina sertifikāta neesību, ja ieraksta nav.
        </p>
      </MapInfoItem>
    </PropertySection>
  );
}
