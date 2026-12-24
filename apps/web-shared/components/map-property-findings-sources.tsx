import { formatDate } from "@shared/lib/map-format";
import {
  lowerFirst,
  type Finding,
  type FindingSource,
  type Findings,
} from "@shared/lib/map-property-findings";
import type { PropertyRisks } from "@shared/lib/map-property-risks";
import type { Check } from "@shared/lib/place-signals";
import { MapInfoItem } from "./map-info";
import { ui } from "./map-property-ui";

/** An ISO date in local form; source text that is not one stays as published. */
export const dateText = (value?: string | null) =>
  value ? (/^\d{4}-\d{2}-\d{2}/.test(value) ? formatDate(value) : value) : "";

export function SourceText({ source }: { source: FindingSource }) {
  return (
    <>
      {source.url ? (
        <a href={source.url} target="_blank" rel="noreferrer">
          {source.name}
        </a>
      ) : (
        source.name
      )}
      {source.date && <> · dati {dateText(source.date)}</>}
    </>
  );
}

function officialEntries(items: Finding[]): Finding[] {
  return items.flatMap((item) => (item.parts.length ? item.parts : [item]));
}

/** The planning layers of one publisher share a line. */
function planningSources(checks: Check[]): FindingSource[] {
  const publishers = new Map<
    string,
    { url: string | null; labels: string[] }
  >();
  for (const { status, source, label } of checks) {
    if (status === "unavailable") continue;
    const publisher = publishers.get(source.name) ?? {
      url: source.url ?? null,
      labels: [],
    };
    publisher.labels.push(lowerFirst(label));
    publishers.set(source.name, publisher);
  }
  return [...publishers].map(([name, { url, labels }]) => ({
    name: `${name} · ${labels.join(", ")}`,
    url,
    licence: "CC0",
  }));
}

/** One line per publisher and date. */
const uniqueSources = (sources: FindingSource[]) =>
  sources.filter(
    (source, index) =>
      sources.findIndex(
        (other) => other.name === source.name && other.date === source.date,
      ) === index,
  );

/** Official names, caveats and publishers behind the findings, for the info footer. */
export default function FindingsSources({
  findings,
  risks,
  checks,
  encumbranceShown,
  encumbranceTotal,
}: {
  findings: Findings;
  risks: PropertyRisks | null | undefined;
  checks: Check[];
  encumbranceShown: number;
  encumbranceTotal: number;
}) {
  const official = officialEntries([...findings.items, ...findings.technical]);
  const riskRows = risks?.rows ?? [];
  const sources = uniqueSources([
    ...findings.sources,
    ...riskRows.flatMap((row) => row.sources),
    ...planningSources(checks),
  ]);
  return (
    <MapInfoItem
      title="Svarīgākais · oficiālie nosaukumi un avoti"
      order={10}
      anchor="findings"
    >
      <p>
        Atzīmes apvieno kadastrā reģistrētos apgrūtinājumus, plānošanas
        dokumentu ierobežojumus, teritorijas ar īpašiem noteikumiem un riska
        pārbaudes. Īsie teikumi ir platformas skaidrojums; juridiski saistošs ir
        tikai oficiālais nosaukums un dokuments. Ieraksta neesamība nav
        apliecinājums, ka ierobežojuma nav; pārbaudi oficiālajā avotā.
      </p>
      <p>
        Signāls ir datu atzīme pēc noteiktiem sliekšņiem, nevis īpašuma vērtības
        vērtējums.
      </p>
      {official.length > 0 && (
        <ul className={ui.sources}>
          {official.map((item) => (
            <li key={item.id}>
              {item.codes[0] && <code>{item.codes[0]}</code>}
              {item.codes[0] && " · "}
              {item.official.join("; ")}
              {item.basis && <> — {item.basis}</>}
            </li>
          ))}
        </ul>
      )}
      {encumbranceTotal > encumbranceShown && (
        <p>
          Kadastra apgrūtinājumu sarakstā parādīti {encumbranceShown} no{" "}
          {encumbranceTotal} ierakstiem.
        </p>
      )}
      {riskRows
        .filter((row) => row.note)
        .map((row) => (
          <p key={row.id}>
            <b>{row.label}.</b> {row.note}
          </p>
        ))}
      {checks
        .filter((check) => check.caveat && check.status !== "outside")
        .map((check) => (
          <p key={check.id}>
            <b>{check.label}.</b> {check.caveat}
          </p>
        ))}
      {checks
        .filter((check) => check.status === "unavailable")
        .map((check) => (
          <p key={check.id}>{check.label}: avots pašlaik nav pieejams.</p>
        ))}
      {sources.length > 0 && (
        <ul className={ui.sources}>
          {sources.map((source, index) => (
            <li key={index}>
              <SourceText source={source} />
              {source.licence && <> · {source.licence}</>}
            </li>
          ))}
        </ul>
      )}
    </MapInfoItem>
  );
}
