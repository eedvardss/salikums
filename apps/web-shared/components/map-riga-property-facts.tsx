"use client";
import { Landmark } from "lucide-react";
import { useEffect, useState } from "react";
import {
  fetchRigaPropertyFacts,
  type RigaPropertyFacts,
} from "@shared/lib/map-georiga";
import { formatDate } from "@shared/lib/map-format";
import { MapInfoItem } from "./map-info";
import {
  Disclosure,
  PropertySection,
  Rows,
  SourceLine,
  ui,
} from "./map-property-ui";

type State = { designation: string; data?: RigaPropertyFacts };

/**
 * GEO RĪGA municipal land, buildings, contracts and heating records whose
 * published cadastral designation equals this object exactly. Hidden when the
 * snapshot is not imported, unreachable or has no exact match.
 */
export default function MapRigaPropertyFacts({
  designation,
}: {
  designation: string;
}) {
  const [state, setState] = useState<State>({ designation: "" });
  const valid = /^(\d{11}|\d{14})$/.test(designation);
  useEffect(() => {
    if (!valid) return;
    const controller = new AbortController();
    setState({ designation });
    fetchRigaPropertyFacts(
      designation,
      AbortSignal.any([controller.signal, AbortSignal.timeout(10_000)]),
    )
      .then((data) => {
        if (!controller.signal.aborted) setState({ designation, data });
      })
      .catch(() => {});
    return () => controller.abort();
  }, [designation, valid]);
  const data = state.designation === designation ? state.data : undefined;
  if (!valid || !data?.groups.length) return null;
  return (
    <>
      {data.groups.map((group) => (
        <PropertySection
          icon={Landmark}
          key={group.kind}
          title={group.label}
          aside={`${group.items.length}${group.limited ? "+" : ""} ${
            group.items.length === 1 ? "ieraksts" : "ieraksti"
          }`}
        >
          {group.items.map((item) => (
            <Disclosure
              key={item.id}
              lead={false}
              quiet
              open={group.items.length === 1}
              title={group.items.length > 1 ? item.title : "Ieraksta dati"}
            >
              <Rows
                rows={item.facts.map((fact) => ({
                  label: fact.label,
                  value: fact.value,
                }))}
              />
            </Disclosure>
          ))}
          {group.limited && (
            <p className={ui.note}>
              Parādīta daļa ierakstu. Pilnu sarakstu skati kartes slānī.
            </p>
          )}
          <MapInfoItem
            title={`${group.label} · avots`}
            order={28}
            anchor={`riga-${group.kind}`}
          >
            <SourceLine
              name={`${group.source.title} · © GEO RĪGA`}
              url={group.source.url}
              licence="CC BY 4.0"
              publishedDate={
                group.source.publishedAt
                  ? formatDate(group.source.publishedAt, "")
                  : undefined
              }
              note={
                group.source.fetchedAt
                  ? `datu kopija ${formatDate(group.source.fetchedAt, "")}`
                  : undefined
              }
            />
            <p>Sasaiste pēc precīza kadastra apzīmējuma {designation}.</p>
          </MapInfoItem>
        </PropertySection>
      ))}
    </>
  );
}
