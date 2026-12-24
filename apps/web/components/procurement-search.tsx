"use client";

import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { date, number, plural } from "@shared/lib/format";
import { contractCoverage } from "@shared/lib/contracts";
import ContractRow from "./contract-row";
import ProcurementHeader from "./procurement-header";
import ScrollResults from "@shared/components/scroll-results";
import {
  DayGroup,
  Facet,
  RailContext,
  RailLinks,
  RailSearch,
  SectionLayout,
  sectionStyles as s,
} from "./section-ui";
import {
  type ContractResults,
  contractRoles,
  useContractSearch,
} from "@shared/components/procurement/use-contract-search";

/** /procurement: published contract documents, latest first. */
export default function ProcurementSearch() {
  const search = useContractSearch();
  const { data, loading, error, stale } = search;
  return (
    <main id="main" className={`browse-page ${s.shell}`}>
      <ProcurementHeader view="contracts" />
      <SectionLayout rail={<ContractsRail search={search} />}>
        <p className={s.summary} aria-live="polite">
          {data && !stale ? (
            <>
              {number(data.total)}{" "}
              {plural(
                data.total,
                "līguma dokumenta ieraksts",
                "līguma dokumentu ieraksti",
              )}
              . <span>Jaunākie publicētie vispirms.</span>
            </>
          ) : (
            <span>
              {error
                ? "Dati šobrīd nav pieejami."
                : "Ielādē līgumu dokumentus…"}
            </span>
          )}
        </p>
        <p className={s.status} role="status">
          {stale && loading
            ? "Meklē…"
            : "Dokumenta summa nav izmaksātais finansējums; grozījumi ir atsevišķi dokumenti."}
          {search.clear && (
            <button type="button" onClick={search.clear}>
              Notīrīt atlasi
            </button>
          )}
        </p>
        <ScrollResults
          flow
          label="Iepirkumu meklēšanas rezultāti"
          initialLoading={!data}
          hasMore={search.hasMore}
          loading={loading}
          error={error}
          onLoadMore={search.loadMore}
          resetKey={search.query}
        >
          <div
            style={{ visibility: stale ? "hidden" : undefined }}
            aria-hidden={stale || undefined}
            inert={stale || undefined}
          >
            {data &&
              (!search.rows.length ? (
                <p className={s.empty}>
                  {search.tooShort ??
                    "Ieraksti nav atrasti. Mēģini citu nosaukumu vai uzņēmuma lomu."}
                </p>
              ) : (
                <>
                  {search.offset > 0 && (
                    <p className={s.status}>
                      Rezultāti sākot no {number(search.offset + 1)}. ieraksta.
                    </p>
                  )}
                  {search.days.map(({ key, heading, aside, items }) => (
                    <DayGroup key={key} heading={heading} aside={aside}>
                      {items.map((item) => (
                        <ContractRow item={item} key={item.id} />
                      ))}
                    </DayGroup>
                  ))}
                </>
              ))}
            {search.capped && (
              <p className={s.empty}>
                Sasniegts atlases ielādes limits. Sašaurini meklējumu, lai
                apskatītu pārējos ierakstus.
              </p>
            )}
          </div>
        </ScrollResults>
        <ContractsDataNote data={data} />
      </SectionLayout>
    </main>
  );
}

function ContractsRail({
  search,
}: {
  search: ReturnType<typeof useContractSearch>;
}) {
  const { q, role, company, companyName, edit, apply } = search;
  return (
    <>
      <RailSearch
        label="Meklēt iepirkumu vai uzņēmumu"
        placeholder="Iepirkums, uzņēmums, numurs"
        value={q}
        onChange={edit}
      />
      {company && (
        <RailContext
          title="Uzņēmums"
          clearLabel="Visi uzņēmumi"
          onClear={() => apply({ company: "" })}
        >
          <Link href={`/company/${company}`}>{companyName || company}</Link>
        </RailContext>
      )}
      <Facet
        title={company ? "Uzņēmuma loma" : "Atrasts kā"}
        value={role}
        onChange={(value) => apply({ role: value })}
        options={contractRoles}
      />
      <RailLinks>
        <Link href="/procurement/tenders">
          Atvērtie konkursi <ArrowRight size={13} aria-hidden="true" />
        </Link>
        <Link
          href={`/projects/opportunities${company ? `?company=${company}` : ""}`}
        >
          Plānotie iepirkumi (CFLA) <ArrowRight size={13} aria-hidden="true" />
        </Link>
      </RailLinks>
    </>
  );
}

function ContractsDataNote({ data }: { data: ContractResults | null }) {
  return (
    <details className={s.sources}>
      <summary>Par datiem un avotiem</summary>
      <p>{contractCoverage(data?.coverage_note)}</p>
      {data && (
        <p>
          {data.snapshot_at && (
            <>Vietējās kopijas datums: {date(data.snapshot_at)}. </>
          )}
          <a href={data.source_url} target="_blank" rel="noreferrer">
            IUB / EIS atvērtie dati
          </a>{" "}
          · <Link href="/sources">Visi datu avoti</Link>
        </p>
      )}
    </details>
  );
}
