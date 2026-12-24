"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { money, number, date } from "@shared/lib/format";
import {
  fundingRoles,
  type FundingProject,
  type FundingResults,
} from "@shared/lib/funding";
import { usePagedResults } from "@shared/components/use-paged-results";
import {
  AboutData,
  Empty,
  More,
  Stats,
  Status,
  TabTitle,
  tab,
} from "@design/company-tab-ui";

const MAX_OFFSET = 10000;
const roles = Object.keys(fundingRoles);
type Totals = {
  all: number;
  byRole: Record<string, number>;
  /** EU funding of the projects the company receives; null when too many to add up. */
  recipientSum: number | null;
};

const request = async (query: string, signal: AbortSignal) => {
  const response = await fetch(`/api/v1/funding?${query}`, { signal });
  if (!response.ok) throw new Error();
  return (await response.json()) as FundingResults;
};

/** Project counts per role, and the funding of the projects the company is the recipient of. */
function useTotals(company: string) {
  const [totals, setTotals] = useState<Totals | null>(null);
  useEffect(() => {
    const abort = new AbortController();
    setTotals(null);
    const base = `company=${company}`;
    Promise.all([
      request(`${base}&limit=1`, abort.signal),
      ...roles.map((role) =>
        request(
          `${base}&role=${role}&limit=${role === "recipient" ? 50 : 1}`,
          abort.signal,
        ),
      ),
    ])
      .then(([all, ...perRole]) => {
        if (abort.signal.aborted) return;
        const recipient = perRole[roles.indexOf("recipient")];
        setTotals({
          all: all.total,
          byRole: Object.fromEntries(
            roles.map((role, index) => [role, perRole[index].total]),
          ),
          recipientSum:
            recipient.total > 0 && recipient.total <= recipient.items.length
              ? recipient.items.reduce(
                  (sum, project) => sum + (project.eu_funding ?? 0),
                  0,
                )
              : null,
        });
      })
      .catch(() => undefined);
    return () => abort.abort();
  }, [company]);
  return totals;
}

function Project({ project }: { project: FundingProject }) {
  const facts = [
    project.roles?.map((role) => fundingRoles[role]).join(" · "),
    project.program_label,
    project.status,
  ].filter(Boolean);
  return (
    <li className={tab.row}>
      <div className={tab.main}>
        <p className={tab.title}>
          <Link href={`/projects/${project.id}`}>{project.name}</Link>
        </p>
        <p className={tab.sub}>{facts.join(" · ")}</p>
      </div>
      <div className={tab.end}>
        <span>{money(project.eu_funding, "EUR")}</span>
      </div>
    </li>
  );
}

/** ES-funded projects the company takes part in: key totals, then a compact list. */
export function CompanyFunding({ company }: { company: string }) {
  return <CompanyFundingResults key={company} company={company} />;
}
function CompanyFundingResults({ company }: { company: string }) {
  const [role, setRole] = useState("all");
  const totals = useTotals(company);
  const { data, busy, error, stale, capped, loadMore } =
    usePagedResults<FundingResults>({
      endpoint: "/api/v1/funding",
      query: `company=${company}&role=${role === "all" ? "" : role}`,
      limit: 12,
      maxOffset: MAX_OFFSET,
      errorMessage: "Neizdevās ielādēt projektus.",
    });
  const items = data?.items || [];
  const sources = new Map(
    items.map((item) => [
      item.source_url,
      { label: item.program_label, snapshot: item.snapshot_at },
    ]),
  );
  return (
    <section aria-labelledby="funding-title">
      <TabTitle id="funding-title">ES projekti</TabTitle>
      {totals && totals.all > 0 && (
        <>
          <Stats
            items={[
              { label: "Projekti", value: number(totals.all) },
              totals.recipientSum != null && {
                label: "ES finansējums kā saņēmējam",
                value: money(totals.recipientSum, "EUR"),
                hint: `${number(totals.byRole.recipient)} ${totals.byRole.recipient === 1 ? "projekts" : "projekti"}, visa projekta summa`,
              },
            ]}
          />
          <div className={tab.filters} role="group" aria-label="Loma projektā">
            {[["all", "Visi"], ...Object.entries(fundingRoles)]
              .filter(([key]) => key === "all" || totals.byRole[key] > 0)
              .map(([key, label]) => (
                <button
                  key={key}
                  type="button"
                  aria-pressed={role === key}
                  onClick={() => setRole(key)}
                >
                  {label}{" "}
                  <span>
                    {number(key === "all" ? totals.all : totals.byRole[key])}
                  </span>
                </button>
              ))}
          </div>
        </>
      )}
      <Status
        error={error}
        loading={stale && !error ? "Ielādē projektus…" : undefined}
        onRetry={loadMore}
      />
      <div
        style={{ visibility: stale ? "hidden" : undefined }}
        aria-hidden={stale || undefined}
        inert={stale || undefined}
      >
        {items.length > 0 && (
          <ul className={tab.list} aria-label="Uzņēmuma finansējuma projekti">
            {items.map((project) => (
              <Project key={project.id} project={project} />
            ))}
          </ul>
        )}
        {data && !items.length && !busy && <Empty>Nav projektu.</Empty>}
        {data && (
          <More
            left={data.total - items.length}
            busy={busy}
            onClick={loadMore}
          />
        )}
      </div>
      <AboutData>
        <p>
          Summas attiecas uz visu projektu. Izpildītāja līgumi un projekta
          maksājumi pieejami projekta skatā.
        </p>
        {capped && (
          <p>
            Sasniegts atlases ielādes limits. Izvēlies konkrētu lomu, lai
            apskatītu pārējos projektus.
          </p>
        )}
        {sources.size > 0 && (
          <ul>
            {[...sources].map(([url, source]) => (
              <li key={url}>
                <a href={url} target="_blank" rel="noreferrer">
                  ES fondu projekti · {source.label}
                </a>{" "}
                · kopija {date(source.snapshot)}
              </li>
            ))}
          </ul>
        )}
      </AboutData>
    </section>
  );
}
