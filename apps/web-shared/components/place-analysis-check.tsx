import type { ReactNode } from "react";
import { ArrowUpRight, ChevronRight } from "lucide-react";
import type { Check } from "@shared/lib/place-signals";
import { MapInfoItem } from "./map-info";

const WIDE_FACT_LENGTH = 70;
const sameText = (a: string, b: string) =>
  a.toLocaleLowerCase("lv") === b.toLocaleLowerCase("lv");

/** One record a check found; `title` is the text already shown above its facts. */
function CheckRecord({
  item,
  title,
  showTitle,
}: {
  item: Check["items"][number];
  title: string;
  showTitle: boolean;
}) {
  const facts = item.facts.filter(
    (fact) =>
      fact.label !== "Apgrūtinājuma veids" || !sameText(fact.value, title),
  );
  return (
    <div className="place-record">
      <dl className="place-facts">
        {showTitle && <dt className="place-item">{item.title}</dt>}
        {facts.map((fact) => (
          <div
            key={fact.label}
            className={
              fact.value.length > WIDE_FACT_LENGTH
                ? "place-fact-wide"
                : undefined
            }
          >
            <dt>{fact.label}</dt>
            <dd>{fact.value}</dd>
          </div>
        ))}
      </dl>
      {item.url && (
        <a
          className="place-document-link"
          href={item.url}
          target="_blank"
          rel="noreferrer"
        >
          Atvērt plānošanas dokumentu{" "}
          <ArrowUpRight size={13} aria-hidden="true" />
        </a>
      )}
      {item.classificationUrl && (
        <p className="place-note">
          Apgrūtinājuma veids:{" "}
          <a href={item.classificationUrl} target="_blank" rel="noreferrer">
            VZD klasifikators · CC BY 4.0
          </a>
        </p>
      )}
    </div>
  );
}

function CheckSource({ check }: { check: Check }) {
  return (
    <MapInfoItem title={`${check.label} · avots un precizitāte`} order={25}>
      {check.caveat && <p className="place-note">{check.caveat}</p>}
      <p className="place-note">
        Avots:{" "}
        {check.source.url ? (
          <a href={check.source.url} target="_blank" rel="noreferrer">
            {check.source.name}
          </a>
        ) : (
          check.source.name
        )}
      </p>
    </MapInfoItem>
  );
}

/** One register check: a signal's title or the check's own label, opening to its records. */
export default function PlaceCheck({
  check,
  signal,
}: {
  check: Check;
  /** Set when the check is listed as something that stands out. */
  signal?: { level: "attention" | "note"; title: string; icon: ReactNode };
}) {
  const several = check.items.length > 1;
  return (
    <details
      className="place-check"
      data-severity={check.severity}
      data-signal={signal?.level}
    >
      <summary>
        {signal?.icon}
        <span className="place-check-text">
          <strong>{signal?.title ?? check.label}</strong>
          {!signal && <small>{check.summary}</small>}
        </span>
        <ChevronRight size={16} aria-hidden="true" />
      </summary>
      <div className="place-check-body">
        {check.items.map((item) => (
          <CheckRecord
            key={item.id}
            item={item}
            title={several ? item.title : (signal?.title ?? "")}
            showTitle={several}
          />
        ))}
        {check.limited && (
          <p className="place-note">
            Rādīti pirmie ieraksti; avotā to ir vairāk.
          </p>
        )}
        <CheckSource check={check} />
      </div>
    </details>
  );
}
