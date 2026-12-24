"use client";
import { useState } from "react";
import HitPreview from "../previews/hit-preview";
import CompanyPreview from "../previews/company-preview";
import { RecentViewTime } from "@shared/components/recent-companies";
import KindChoice from "../search/kind-choice";
import SearchField from "../search/search-field";
import SearchResults from "../search/search-results";
import { useLandingSearch } from "@shared/components/search/use-landing-search";
import {
  clearRecentCompanies,
  useRecentCompanies,
} from "@shared/components/use-recent-companies";
import {
  searchKinds,
  type SearchKind,
} from "@shared/components/use-universal-search";
import { useMarkedRow } from "../workbench/marked-row";
import { PreviewToggle } from "../workbench/pane-header";
import { RailChoice } from "../workbench/rail";
import { SiteSections } from "../workbench/section-links";
import Workbench from "../workbench/workbench";
import { date, number } from "@shared/lib/format";
import type { RankingResult } from "@shared/lib/rankings";
import CompanyTable from "./company-table";
import type { LandingFigures } from "./landing-data";
import styles from "./landing.module.css";

const RECENT = 5;

/** Search first; under it the companies to start from and a preview of the marked one. */
export default function Landing({
  figures,
  largest,
}: {
  figures: LandingFigures;
  largest: RankingResult | null;
}) {
  const search = useLandingSearch();
  const typing = !!search.trimmed;
  const recent = useRecentCompanies()?.items.slice(0, RECENT) ?? [];
  const top = largest?.items ?? [];
  const starters = [
    ...recent.map(({ id }) => id),
    ...top.map((item) => item.registration_number),
  ];
  const { marked, rowProps } = useMarkedRow(starters.length);
  const [announcement, setAnnouncement] = useState("");
  const hit = search.data.items[Math.max(0, search.active)];
  const now = Date.now();

  function clearHistory() {
    clearRecentCompanies();
    setAnnouncement("Skatīto uzņēmumu vēsture notīrīta.");
    // The list goes away with the button; keep the focus in the search.
    search.input.current?.focus({ preventScroll: true });
  }

  return (
    <Workbench
      railLabel="Sadaļas"
      workLabel="Meklēšana"
      rail={
        <>
          <div className={styles.railKinds}>
            <RailChoice
              title="Meklēt"
              kind="entry"
              value={search.kind}
              options={search.kinds.map((kind) => ({
                value: kind,
                label: searchKinds[kind].label,
              }))}
              onChange={(kind) => {
                search.setKind(kind as SearchKind);
                search.input.current?.focus();
              }}
            />
          </div>
          <SiteSections />
          <Freshness figures={figures} />
        </>
      }
      preview
      side={
        typing ? (
          hit && <HitPreview hit={hit} />
        ) : starters.length ? (
          <CompanyPreview id={starters[marked]} />
        ) : null
      }
    >
      <h1 className="sr-only">Meklēšana Latvijas atvērtajos datos</h1>
      <div className={styles.search}>
        <SearchField search={search} />
        <PreviewToggle />
      </div>
      <KindChoice search={search} className={styles.kinds} />
      <SearchResults search={search} className={styles.results} />
      <p className="sr-only" role="status">
        {announcement}
      </p>
      {!typing && recent.length > 0 && (
        <CompanyTable
          caption={
            <span className={styles.caption}>
              Nesen skatītie
              <button type="button" onClick={clearHistory}>
                Notīrīt vēsturi
              </button>
            </span>
          }
          headings={{ detail: "Reģistrācijas numurs", value: "Skatīts" }}
          rows={recent.map((item) => ({
            id: item.id,
            name: item.name,
            detail: item.id,
            value: <RecentViewTime item={item} now={now} />,
          }))}
          rowProps={rowProps}
        />
      )}
      {!typing && largest && (
        <CompanyTable
          caption={`Lielākie pēc apgrozījuma, ${largest.year}. gads`}
          headings={{ lead: "Nr.", detail: "Nozare", value: "Milj. EUR" }}
          rows={top.map((item) => ({
            id: item.registration_number,
            name: item.name,
            lead: item.rank,
            detail: item.industry_name,
            value: millions(item.value),
          }))}
          rowProps={(index) => rowProps(recent.length + index)}
        />
      )}
    </Workbench>
  );
}

/** One decimal always, so the column lines up. */
const millions = (value: number | null) =>
  value == null
    ? "—"
    : (value / 1e6).toLocaleString("lv-LV", {
        minimumFractionDigits: 1,
        maximumFractionDigits: 1,
      });

function Freshness({ figures }: { figures: LandingFigures }) {
  const rows: [string, string | null][] = [
    ["Uzņēmumi", figures.companies && number(figures.companies)],
    ["Atvērtie konkursi", figures.openTenders && number(figures.openTenders)],
    ["ES fondu projekti", figures.projects && number(figures.projects)],
    ["Reģistra dati", figures.snapshot && date(figures.snapshot)],
  ].filter((row): row is [string, string] => !!row[1]);
  return (
    <dl className={styles.freshness}>
      {rows.map(([label, value]) => (
        <div key={label}>
          <dt>{label}</dt>
          <dd>{value}</dd>
        </div>
      ))}
    </dl>
  );
}
