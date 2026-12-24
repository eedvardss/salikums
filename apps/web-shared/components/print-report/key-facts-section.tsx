import type { Financial, Profile } from "@shared/lib/types";
import { number } from "@shared/lib/format";
import {
  financialHighlights,
  periodLabel,
} from "@shared/lib/financial-highlights";
import {
  altmanZ,
  ratioText,
  scoreText,
  zoneLabels,
  type Altman,
  type CapitalRow,
} from "@shared/lib/risk-indicator";
import { companySignals } from "@shared/lib/signals";
import { checkedLists, type CompanySanctions } from "@shared/lib/sanctions";
import {
  factSourceCaption,
  type RegisterHighlight,
} from "@shared/lib/register-facts";

/** "Svarīgākais": official flags, highlights, the Altman indicator and signals. */
export function KeyFactsSection({
  data,
  flags,
  selected,
  series,
  sanctions,
}: {
  data: Profile;
  flags: RegisterHighlight[];
  selected?: Financial;
  series: Financial[];
  /** Null when the screening is not available. */
  sanctions: CompanySanctions | null;
}) {
  const capital = data.sections.find((s) => s.id === "equity_capitals")
    ?.rows as CapitalRow[] | undefined;
  const { highlights, unavailable } = selected
    ? financialHighlights(selected, series)
    : { highlights: [], unavailable: [] };
  const altman = altmanZ(
    selected,
    data.financials,
    data.company.industry,
    capital,
  );
  const signals = companySignals(
    data,
    selected,
    sanctions
      ? { counts: sanctions.counts, lists: checkedLists(sanctions.checked) }
      : null,
  );
  if (!highlights.length && !flags.length && !altman && !signals.length)
    return null;
  return (
    <section>
      <h2>Svarīgākais</h2>
      <ul className="pr-list">
        {flags.map((flag) => (
          <li key={flag.family}>
            {flag.text}
            <span className="pr-note">
              {flag.period}
              {flag.source
                ? ` · ${flag.source.title}, ${flag.source.publisher}, ${factSourceCaption(flag.source)}`
                : ""}
            </span>
          </li>
        ))}
        {highlights.map((h) => (
          <li key={h.kind}>
            {h.text}
            <span className="pr-note">
              {h.period} · {h.formula}: {h.result}
            </span>
          </li>
        ))}
      </ul>
      {unavailable.length > 0 && (
        <p className="pr-note">
          Nav pietiekamu datu: {unavailable.join("; ")}.
        </p>
      )}
      {altman && <AltmanSummary altman={altman} />}
      {signals.length > 0 && (
        <>
          <h3>Signāli · {number(signals.length)}</h3>
          <ul className="pr-list">
            {signals.map((s) => (
              <li key={s.key}>
                {s.text}
                <span className="pr-note">{s.source}</span>
              </li>
            ))}
          </ul>
          <p className="pr-note">
            Skaits parāda avotus, kuros ir ieraksti; tas nav vērtējums.
          </p>
        </>
      )}
    </section>
  );
}

function AltmanSummary({ altman }: { altman: Altman }) {
  return (
    <p className="pr-block">
      <strong>
        Altman Z″ = {scoreText(altman.score)} · {zoneLabels[altman.zone]}
      </strong>{" "}
      ({periodLabel(altman.report)}). Z″ = 6,56·X1 + 3,26·X2 + 6,72·X3 +
      1,05·X4;{" "}
      {altman.terms
        .map((t) => `${t.key.toUpperCase()} = ${ratioText(t.ratio)}`)
        .join(", ")}
      . Statistisks rādītājs, nevis kredītreitings; modelis izstrādāts ASV
      uzņēmumiem un Latvijas uzņēmumiem nav validēts. Pašu kapitāls bez
      pamatkapitāla aizstāj nesadalīto peļņu, jo UR atvērtajos datos tā nav.
    </p>
  );
}
