"use client";
import { HardHat } from "lucide-react";
import { useEffect, useState } from "react";
import { formatDate } from "@shared/lib/map-format";
import { bisSafeUrl, type ConstructionCases } from "../lib/procurement-extras";
import { MapInfoItem } from "./map-info";
import { Disclosure, PropertySection, SourceLine, ui } from "./map-property-ui";
import styles from "@design/map-property-construction.module.css";

const PAGE = 5;

/** BIS construction cases of this building, or of any building on this parcel.
 * Keyed by the parent per property, so the list always starts collapsed. */
export default function MapPropertyConstruction({
  kind,
  reference,
}: {
  kind: "building" | "parcel";
  reference: string;
}) {
  const key = `${kind}/${reference}`;
  const [state, setState] = useState<{
    key: string;
    data?: ConstructionCases;
    error?: boolean;
  }>({ key: "" });
  const [attempt, setAttempt] = useState(0);
  const [shown, setShown] = useState(PAGE);
  useEffect(() => {
    const controller = new AbortController();
    setState({ key });
    setShown(PAGE);
    fetch(`/api/v1/map/construction-cases/${kind}/${reference}`, {
      signal: AbortSignal.any([controller.signal, AbortSignal.timeout(12_000)]),
    })
      .then(async (response) => {
        if (!response.ok) throw new Error("Construction cases unavailable");
        return (await response.json()) as ConstructionCases;
      })
      .then((data) => {
        if (!controller.signal.aborted) setState({ key, data });
      })
      .catch(() => {
        if (!controller.signal.aborted) setState({ key, error: true });
      });
    return () => controller.abort();
  }, [kind, reference, key, attempt]);
  const current = state.key === key ? state : { key };
  const data = current.data;
  if (current.error)
    return (
      <p className={ui.status}>
        Būvniecības lietas nav pieejamas.{" "}
        <button
          type="button"
          className={ui.more}
          onClick={() => setAttempt((n) => n + 1)}
        >
          Mēģināt vēlreiz
        </button>
      </p>
    );
  if (!data || !data.available || !data.count || !data.items) return null;
  const modified = data.sources?.find(
    (source) => source.key === "bis_cases",
  )?.source_modified_at;
  return (
    <PropertySection
      icon={HardHat}
      title={
        kind === "building" ? "Būvniecības lietas ēkā" : "Būvniecības lietas"
      }
      label="Būvniecības lietas"
      aside={
        <>
          {data.count} {data.count === 1 ? "lieta" : "lietas"}
          {data.active ? (
            <span className={styles.live}> · {data.active} notiek</span>
          ) : null}
        </>
      }
    >
      <Disclosure
        lead={false}
        quiet
        open={data.count <= 2}
        title={`Skatīt lietas · ${data.count}`}
      >
        <ul className={styles.cases}>
          {data.items.slice(0, shown).map((item) => (
            <li className={styles.case} key={item.case_number}>
              <span className={styles.stage} data-active={item.active}>
                {item.stage}
              </span>
              <span className={styles.date}>
                {item.created_on ? formatDate(item.created_on) : ""}
              </span>
              <span className={styles.what}>
                {item.name || item.application_type || "Būvniecības lieta"}
                <small>
                  {[item.construction_kind, item.application_type]
                    .filter(
                      (part, index, all) => part && all.indexOf(part) === index,
                    )
                    .filter((part) => part !== item.name)
                    .join(" · ")}
                </small>
                <small>
                  {item.case_number}
                  {item.authority ? ` · ${item.authority}` : ""}
                </small>
              </span>
            </li>
          ))}
        </ul>
        {shown < data.items.length && (
          <button
            type="button"
            className={ui.more}
            onClick={() => setShown((n) => n + 20)}
          >
            Rādīt vēl · {data.items.length - shown}
          </button>
        )}
        {data.count > data.items.length && (
          <p className={ui.note}>
            Parādītas {data.items.length} jaunākās no {data.count} lietām.
          </p>
        )}
      </Disclosure>
      <MapInfoItem
        title="Būvniecības lietas · BIS atvērtie dati"
        order={22}
        anchor="construction"
      >
        <SourceLine
          name="BVKB · Būvniecības lietu saraksts"
          url="https://data.gov.lv/dati/dataset/bis_jlyakg7hgslonjnwyrwc6w"
          licence="CC0"
          publishedDate={modified ? formatDate(modified) : undefined}
        />
        <p>
          <a href={bisSafeUrl(data.bis_url)} target="_blank" rel="noreferrer">
            Meklēt lietu BIS ↗
          </a>
        </p>
        <p>
          Būvniecības lietas pēc kadastra apzīmējuma; dati neapliecina pašreiz
          notiekošus būvdarbus.
        </p>
      </MapInfoItem>
    </PropertySection>
  );
}
