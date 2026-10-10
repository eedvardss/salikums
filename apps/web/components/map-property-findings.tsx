"use client";
import {
  Droplets,
  Factory,
  Flame,
  HardHat,
  Landmark,
  ListChecks,
  Map as MapIcon,
  Plane,
  RadioTower,
  Route,
  TrainFront,
  Trees,
  Volume2,
  Waves,
  Zap,
  type LucideIcon,
} from "lucide-react";
import { MapInfoItem } from "./map-info";
import { formatDate } from "@/lib/map-format";
import {
  areaText,
  lowerFirst,
  quietLine,
  type Finding,
  type FindingSource,
  type Findings,
  type QuietEntry,
} from "@/lib/map-property-findings";
import type { PropertyRisks } from "@/lib/map-property-risks";
import type { Check } from "@/lib/place-signals";
import { Detail, Disclosure, PropertySection, ui } from "./map-property-ui";

const when = (value?: string | null) =>
  value ? (/^\d{4}-\d{2}-\d{2}/.test(value) ? formatDate(value) : value) : "";

/** "5 atzīmes": …1 (not 11) takes the singular, …0 and 11–19 the genitive plural. */
function marks(count: number) {
  const word =
    count % 10 === 1 && count % 100 !== 11
      ? "atzīme"
      : count % 10 === 0 || (count % 100 >= 11 && count % 100 <= 19)
        ? "atzīmju"
        : "atzīmes";
  return `${count} ${word}`;
}

function SourceText({ source }: { source: FindingSource }) {
  return (
    <>
      {source.url ? (
        <a href={source.url} target="_blank" rel="noreferrer">
          {source.name}
        </a>
      ) : (
        source.name
      )}
      {source.date && <> · dati {when(source.date)}</>}
    </>
  );
}

function FindingDetail({ finding }: { finding: Finding }) {
  return (
    <Detail
      rows={[
        {
          label: "Oficiālais nosaukums",
          value: finding.official.join("; "),
        },
        { label: "Platība", value: areaText(finding.areaM2) },
        { label: "Likumiskais pamats", value: finding.basis },
        ...finding.facts.map((fact) => ({
          label: fact.label,
          value: fact.value,
        })),
        {
          label: "Avots",
          value: finding.sources.length ? (
            <>
              {finding.sources.map((source, index) => (
                <span key={index}>
                  {index > 0 && <br />}
                  <SourceText source={source} />
                </span>
              ))}
            </>
          ) : undefined,
        },
        {
          label: "Dokuments",
          value: finding.link ? (
            <a href={finding.link.href} target="_blank" rel="noreferrer">
              {finding.link.label} ↗
            </a>
          ) : undefined,
        },
      ]}
    />
  );
}

/** Category icons, matched on the official names first and the plain sentence second. */
const ICONS: [RegExp, LucideIcon][] = [
  [/kultūr|pieminek|unesco|mantojum/i, Landmark],
  [/aviāc|lidost|lidlauk|gaisa kuģ|radionavig|radiolokāc/i, Plane],
  [/troksn|trokšņ/i, Volume2],
  [/plūd|applūst|ūdensteces|krast|virszemes ūdens|ūdensobjekt/i, Waves],
  [/piesārņ|degradēt/i, Factory],
  [/elektr|transformator/i, Zap],
  [/gāz|naft|siltumapgād|siltumtīkl/i, Flame],
  [/ūdensvad|kanalizāc|meliorāc|drenāž|ūdensapgād/i, Droplets],
  [/sakaru|elektronisko sakaru/i, RadioTower],
  [/dzelzceļ/i, TrainFront],
  [/ceļ|iela|sarkanās līnij|servitūt|brauktuv/i, Route],
  [/mež|dabas|natura|mikroliegum|aizsargājam|biotop|koku/i, Trees],
  [/būvniecības lieta|būvatļauj|jaunbūv|pārbūv|nojaukšan|patvaļīg/i, HardHat],
  [/plānoj|zonēj|izmantošan|tin\b|apbūv|teritorij/i, MapIcon],
];

function findingIcon(finding: Finding): LucideIcon | undefined {
  const text = [...finding.official, finding.title].join(" ");
  return ICONS.find(([pattern]) => pattern.test(text))?.[1];
}

/** "Name — what it means": the name leads, the explanation is the muted second line. */
function splitTitle(title: string) {
  const at = title.indexOf(" — ");
  return at > 0
    ? { name: title.slice(0, at), meaning: title.slice(at + 3) }
    : { name: title, meaning: "" };
}

const SHOWN = 4;

function FindingRow({ finding }: { finding: Finding }) {
  const { name, meaning } = splitTitle(finding.title);
  return (
    <Disclosure
      title={name}
      hint={
        meaning
          ? meaning.charAt(0).toLocaleUpperCase("lv") + meaning.slice(1)
          : undefined
      }
      icon={findingIcon(finding)}
      severity={finding.severity}
      value={
        finding.parts.length ? (
          <span className={ui.chip}>{finding.parts.length}</span>
        ) : undefined
      }
    >
      {finding.parts.length ? (
        <ul className={ui.sublist}>
          {finding.parts.map((part) => (
            <li key={part.id}>
              <b>{part.title}</b>
              <FindingDetail finding={part} />
            </li>
          ))}
        </ul>
      ) : (
        <FindingDetail finding={finding} />
      )}
    </Disclosure>
  );
}

const STATE_HEADING: Record<QuietEntry["state"], string> = {
  clear: "Pārbaudīts, nav konstatēts",
  nodata: "Nav datu šai teritorijai",
  unavailable: "Avots pašlaik nav pieejams",
};

function QuietDetails({ findings }: { findings: Findings }) {
  const groups: [QuietEntry["state"], QuietEntry[]][] = [
    ["clear", findings.clear],
    ["nodata", findings.nodata],
    ["unavailable", findings.unavailable],
  ];
  return (
    <>
      {groups
        .filter(([, entries]) => entries.length)
        .map(([state, entries]) => (
          <div key={state}>
            <p className={ui.sub3}>{STATE_HEADING[state]}</p>
            <ul className={ui.sublist}>
              {entries.map((entry) => (
                <li key={entry.id}>
                  <b>
                    {entry.label.charAt(0).toLocaleUpperCase("lv") +
                      entry.label.slice(1)}
                  </b>
                  <Detail
                    rows={entry.detail.map((line) => ({
                      label: line.label,
                      value: [line.value, when(line.date)]
                        .filter(Boolean)
                        .join(" · "),
                    }))}
                  />
                </li>
              ))}
            </ul>
          </div>
        ))}
      {findings.technical.length > 0 && (
        <div>
          <p className={ui.sub3}>Tehniskas kadastra atzīmes</p>
          <p>
            Kadastrālās vērtēšanas palīgteritorijas ({findings.technical.length}
            ): ierobežojumus pašas par sevi neuzliek; oficiālie nosaukumi ir
            sadaļā “Avoti un aprēķini”.
          </p>
        </div>
      )}
    </>
  );
}

function officialList(items: Finding[]): Finding[] {
  return items.flatMap((item) => (item.parts.length ? item.parts : [item]));
}

/**
 * "Svarīgākais": every real restriction and signal in one list, each as one plain sentence.
 * Opening an item shows the official name, size, legal basis and source. Everything checked
 * without a finding is one quiet line that keeps "nav konstatēts" and "nav datu" apart.
 */
export default function MapPropertyFindings({
  findings,
  checking,
  riskError,
  onRetry,
  risks,
  checks,
  encumbranceShown,
  encumbranceTotal,
  encumbranceMissing,
  onEncumbranceRetry,
}: {
  findings: Findings;
  checking: boolean;
  riskError: boolean;
  onRetry: () => void;
  risks: PropertyRisks | null | undefined;
  /** The planning point checks: their caveats and unavailable sources are listed as sources. */
  checks: Check[];
  encumbranceShown: number;
  encumbranceTotal: number;
  /** VZD's encumbrance file was briefly unreachable for this object. */
  encumbranceMissing?: boolean;
  onEncumbranceRetry?: () => void;
}) {
  const { items } = findings;
  const quiet = quietLine(findings);
  const hasQuiet =
    findings.clear.length +
      findings.nodata.length +
      findings.unavailable.length +
      findings.technical.length >
    0;
  const official = officialList([...items, ...findings.technical]);
  // One line per publisher and date; the planning layers of one publisher share a line.
  const planningLayers = new Map<
    string,
    { source: FindingSource; labels: string[] }
  >();
  for (const check of checks.filter((c) => c.status !== "unavailable")) {
    const entry = planningLayers.get(check.source.name) ?? {
      source: {
        name: check.source.name,
        url: check.source.url ?? null,
        licence: "CC0",
      },
      labels: [],
    };
    entry.labels.push(lowerFirst(check.label));
    planningLayers.set(check.source.name, entry);
  }
  const sources: FindingSource[] = [
    ...findings.sources,
    ...(risks?.rows ?? []).flatMap((row) => row.sources),
    ...[...planningLayers.values()].map(({ source, labels }) => ({
      ...source,
      name: `${source.name} · ${labels.join(", ")}`,
    })),
  ].filter(
    (source, index, all) =>
      all.findIndex(
        (other) => other.name === source.name && other.date === source.date,
      ) === index,
  );
  return (
    <PropertySection
      icon={ListChecks}
      title="Svarīgākais"
      aside={items.length ? marks(items.length) : undefined}
    >
      {items.slice(0, SHOWN).map((finding) => (
        <FindingRow key={finding.id} finding={finding} />
      ))}
      {items.length > SHOWN && (
        <Disclosure
          quiet
          lead={false}
          title={`Vēl ${marks(items.length - SHOWN)}`}
        >
          {items.slice(SHOWN).map((finding) => (
            <FindingRow key={finding.id} finding={finding} />
          ))}
        </Disclosure>
      )}
      {!items.length && !checking && !riskError && !encumbranceMissing && (
        <p className={ui.status}>
          Reģistros šim objektam nav atrastu apgrūtinājumu vai riska atzīmju.
        </p>
      )}
      {checking && (
        <p className={ui.status} role="status">
          Pārbauda reģistrus…
        </p>
      )}
      {encumbranceMissing && (
        <p className={ui.status}>
          Kadastra apgrūtinājumi pašlaik nav pieejami.{" "}
          <button
            type="button"
            className={ui.more}
            onClick={onEncumbranceRetry}
          >
            Mēģināt vēlreiz
          </button>
        </p>
      )}
      {riskError && (
        <p className={ui.status}>
          Riski un apkārtne nav pieejami.{" "}
          <button type="button" className={ui.more} onClick={onRetry}>
            Mēģināt vēlreiz
          </button>
        </p>
      )}
      {hasQuiet && (
        <Disclosure quiet lead={false} title={quiet || "Citas pārbaudes"}>
          <QuietDetails findings={findings} />
        </Disclosure>
      )}
      <MapInfoItem
        title="Svarīgākais · oficiālie nosaukumi un avoti"
        order={10}
        anchor="findings"
      >
        <p>
          Atzīmes apvieno kadastrā reģistrētos apgrūtinājumus, plānošanas
          dokumentu ierobežojumus, teritorijas ar īpašiem noteikumiem un riska
          pārbaudes. Īsie teikumi ir platformas skaidrojums; juridiski saistošs
          ir tikai oficiālais nosaukums un dokuments. Ieraksta neesamība nav
          apliecinājums, ka ierobežojuma nav; pārbaudi oficiālajā avotā.
        </p>
        <p>
          Signāls ir datu atzīme pēc noteiktiem sliekšņiem, nevis īpašuma
          vērtības vērtējums.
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
        {(risks?.rows ?? [])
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
    </PropertySection>
  );
}
