"use client";

import { date, number } from "@shared/lib/format";
import {
  percent,
  type ProcurementActivity,
  type ProcurementSource,
} from "@shared/lib/procurement";
import type { CatalogueOrders } from "@shared/lib/procurement-extras";
import { safeUrl } from "@shared/lib/supplemental";
import {
  contractStats,
  uniqueSources,
  yearSpan,
} from "@shared/lib/company-procurement";
import {
  AboutData,
  Stats,
  Status,
  TabTitle,
  tab,
  useFetched,
} from "@design/company-tab-ui";
import { BuyerOverview } from "./company-procurement/buyer-overview";
import {
  MatchedTenders,
  OpenTenders,
} from "@design/company-procurement/tenders";
import {
  Contracts,
  type ContractsSection,
} from "@design/company-procurement/contracts";
import { Offers, Participation } from "@design/company-procurement/bidding";
import { IubAwards } from "@design/company-procurement/iub-awards";
import { CatalogueSideBlock } from "./company-procurement/catalogue";
import { useAwardPages } from "./company-procurement/use-award-pages";
import styles from "@design/company-procurement.module.css";

const sourceLine = (source: ProcurementSource) => (
  <li key={source.key}>
    <a href={source.dataset_url} target="_blank" rel="noreferrer">
      {source.title}
    </a>{" "}
    · {source.licence} · kopija {date(source.acquired_at)}
  </li>
);

/**
 * Iepirkumi: the numbers first (contracts, bids, wins, open tenders), then compact lists for
 * contracts, competitors and recent bids, IUB awards outside EIS and e-catalogue orders.
 * Every method note and source line sits in the one "Par datiem" at the bottom.
 */
export default function CompanyProcurement({
  company,
  contracts,
}: {
  company: string;
  contracts?: ContractsSection;
}) {
  const activity = useFetched<ProcurementActivity>(
    `/api/v1/companies/${company}/procurement-activity`,
    "Iepirkumu dalības datus neizdevās ielādēt.",
  );
  const catalogue = useFetched<CatalogueOrders>(
    `/api/v1/companies/${company}/catalogue-orders`,
    "E-kataloga datus neizdevās ielādēt.",
  );
  const awardPages = useAwardPages(company);
  const awards = awardPages.awards;

  const rows = contracts?.rows || [];
  const act = activity.data?.available ? activity.data : null;
  const open = act?.open_tenders;
  const bidding = act?.bidding;
  const competition = act?.competition;
  const awardsShown = awards?.available && awards.total > 0;
  const catalogueData = catalogue.data?.available ? catalogue.data : null;
  const hasAnything =
    rows.length > 0 ||
    Boolean(open?.total || bidding || competition || awardsShown) ||
    Boolean(catalogueData?.as_supplier || catalogueData?.as_buyer);
  const loading = !activity.data && !activity.error;

  const sources = uniqueSources(
    act?.sources,
    awards?.sources,
    catalogueData?.sources,
  );
  const winRate =
    bidding && bidding.procurements > 0
      ? percent(bidding.won_procurements / bidding.procurements)
      : null;
  return (
    <section aria-labelledby="procurement-title" className={styles.tab}>
      <TabTitle id="procurement-title">Iepirkumi</TabTitle>
      <Stats
        items={[
          ...contractStats(rows),
          bidding && {
            label: "Piedalījies iepirkumos",
            value: number(bidding.procurements),
            hint: yearSpan(bidding.first_year, bidding.last_year),
          },
          bidding && {
            label: "Uzvarējis",
            value: number(bidding.won_procurements),
            hint: winRate ? `uzvaru īpatsvars ${winRate}` : undefined,
          },
          open &&
            open.total > 0 && {
              label: "Atvērtie konkursi",
              value: number(open.total),
              hint: "kā pasūtītājam",
            },
        ]}
      />
      <Status
        loading={loading ? "Ielādējam iepirkumu datus…" : undefined}
        error={activity.error}
        onRetry={activity.retry}
      />
      <BuyerOverview company={company} />
      {open && open.total > 0 && (
        <OpenTenders tenders={open} company={company} />
      )}
      <MatchedTenders company={company} />
      {contracts && rows.length > 0 && (
        <Contracts section={contracts} company={company} />
      )}
      {bidding && <Participation bidding={bidding} />}
      {competition && <Offers competition={competition} />}
      {awards && awardsShown && (
        <IubAwards
          awards={awards}
          items={awardPages.items}
          loading={awardPages.busy}
          onMore={awardPages.loadMore}
        />
      )}
      {awardPages.moreError && (
        <Status error={awardPages.moreError} onRetry={awardPages.loadMore} />
      )}
      {awardPages.error && (
        <Status error={awardPages.error} onRetry={awardPages.retry} />
      )}
      {catalogueData?.as_supplier && (
        <CatalogueSideBlock
          title="E-katalogs · pārdošana"
          partyTitle="Pasūtītāji"
          side={catalogueData.as_supplier}
        />
      )}
      {catalogueData?.as_buyer && (
        <CatalogueSideBlock
          title="E-katalogs · pirkumi"
          partyTitle="Piegādātāji"
          side={catalogueData.as_buyer}
        />
      )}
      {catalogue.error && (
        <Status error={catalogue.error} onRetry={catalogue.retry} />
      )}
      {!loading && !hasAnything && !activity.error && (
        <p className={tab.empty}>Iepirkumu ierakstu nav.</p>
      )}
      <AboutData>
        {rows.length > 0 && (
          <p>
            Līguma dokumenta summa nav faktiskais maksājums. Vienam iepirkumam
            var būt vairāki līgumi vai grozījumi; kopsumma saskaita dokumentu
            summas.{" "}
            {contracts && safeUrl(contracts.source) && (
              <a
                href={safeUrl(contracts.source)!}
                target="_blank"
                rel="noreferrer"
              >
                Atvērt datu avotu
              </a>
            )}
          </p>
        )}
        {act?.notes?.tenders && open && open.total > 0 && (
          <p>{act.notes.tenders}</p>
        )}
        {act?.notes?.competition && competition && (
          <p>{act.notes.competition}</p>
        )}
        {act?.notes?.bidding && bidding && <p>{act.notes.bidding}</p>}
        {awardsShown && awards?.note && <p>{awards.note}</p>}
        {catalogueData?.note && <p>{catalogueData.note}</p>}
        {sources.length > 0 && <ul>{sources.map(sourceLine)}</ul>}
      </AboutData>
    </section>
  );
}
