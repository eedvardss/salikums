"use client";
import { useRef, useState } from "react";
import { ArrowDown, Printer } from "lucide-react";
import type { Profile } from "@shared/lib/types";
import { isCalendarYearEurReport } from "@shared/lib/financial";
import { companyInsightName } from "@shared/lib/financial-insights";
import { companyFacts } from "@shared/lib/company-facts";
import { companyTopics } from "@shared/lib/company-topics";
import { currentMinWage, registerHighlights } from "@shared/lib/register-facts";
import FinancialHighlights from "@shared/components/financial-highlights";
import RiskIndicator from "@/components/risk-indicator";
import PrintReportAction from "@shared/components/print-report";
import CompanyHero, { heroStyles } from "./company-hero";
import { useRecordCompanyView } from "@shared/components/use-recent-companies";
import { FinanceSection } from "./company-profile/finance-section";
import { FactsDialog } from "@shared/components/company-profile/facts-dialog";
import { ProfileSources } from "./company-profile/profile-sources";
import { TopicPanel } from "./company-profile/topic-panel";
import { TopicTabs } from "./company-profile/topic-tabs";
import { useDetailsFragment } from "./company-profile/use-details-fragment";
import { useExploreHint } from "./company-profile/use-explore-hint";
import { useReportSelection } from "@shared/components/company-profile/use-report-selection";
import { useTabStripScroll } from "./company-profile/use-tab-strip-scroll";
import { useTopicTabs } from "./company-profile/use-topic-tabs";

/**
 * The company page: hero, finances and summary up top, then the detail tabs, the
 * data sources and the register-details dialog.
 */
export default function CompanyProfile({
  data,
  initialSection = "people",
}: {
  data: Profile;
  initialSection?: string;
}) {
  const { company, financials, vat } = data,
    id = company.registration_number;
  const wages = data.wages || { latest: null, history: [] };
  const flags = registerHighlights(data.register_facts);
  const minWage = currentMinWage(data.register_facts?.items || []);
  useRecordCompanyView(id, company.name);
  const selection = useReportSelection(financials);
  const { series, selected } = selection;
  const explore = useExploreHint();
  const { topic, visited, chooseTopic, topicsRef } = useTopicTabs(
    initialSection,
    explore.dismiss,
  );
  useDetailsFragment(initialSection);
  useTabStripScroll(topicsRef, topic, data);
  // Report preselected in the full statement when a highlight's source is opened.
  const [reportFocus, setReportFocus] = useState<string>();
  const openReport = (reportId: string) => {
    setReportFocus(reportId);
    chooseTopic("reports", true);
  };
  const [factsOpen, setFactsOpen] = useState(false);
  const factsOpener = useRef<HTMLElement | null>(null);
  const topics = companyTopics(data);
  const entryPoints = [
    ...(company.industry && financials.some(isCalendarYearEurReport)
      ? [["competitors", "Salīdzināt ar nozari"]]
      : []),
    ...(data.funding_count ? [["funding", "Sekot publiskajai naudai"]] : []),
  ];
  const facts = companyFacts(company, vat);
  return (
    <>
      <main className="centrs" id="main">
        <section className="centrs-opening">
          <CompanyHero
            data={data}
            name={companyInsightName(company)}
            onFacts={(button) => {
              factsOpener.current = button;
              setFactsOpen(true);
            }}
            onTopic={chooseTopic}
            print={
              <PrintReportAction
                data={data}
                facts={facts}
                series={series}
                selected={selected}
                className={heroStyles.icon}
                title="Drukāt / PDF"
              >
                <Printer size={16} aria-hidden="true" />
              </PrintReportAction>
            }
            industryCompare={entryPoints.some(([key]) => key === "competitors")}
            links={entryPoints.filter(([key]) => key !== "competitors")}
          />
          <FinanceSection
            selection={selection}
            wages={wages}
            minWage={minWage}
          />
          <div className="centrs-summary">
            <div className="centrs-summary-main">
              {(selected || flags.length > 0) && (
                <FinancialHighlights
                  selected={selected}
                  flags={flags}
                  onOpenRecords={() => chooseTopic("records", true)}
                  reports={series}
                  onOpenReport={openReport}
                />
              )}
              <RiskIndicator
                data={data}
                selected={selected}
                onOpenReport={openReport}
                onOpenSection={(key) => chooseTopic(key, true)}
              />
            </div>
            <a
              className="explore"
              href="#details"
              aria-label="Vairāk par uzņēmumu"
              aria-hidden={explore.dismissed}
              tabIndex={explore.dismissed ? -1 : 0}
              data-dismissed={explore.dismissed}
              onClick={explore.dismiss}
            >
              <ArrowDown size={22} aria-hidden="true" />
            </a>
          </div>
        </section>
        <section className="centrs-details" id="details" tabIndex={-1}>
          <TopicTabs
            topics={topics}
            topic={topic}
            onChoose={chooseTopic}
            navRef={topicsRef}
          />
          {visited.map((key) => (
            <TopicPanel
              key={key}
              topicKey={key}
              hidden={topic !== key}
              data={data}
              reportType={selection.type}
              reports={selection.reports}
              reportFocus={reportFocus}
            />
          ))}
        </section>
        <ProfileSources
          sources={data.sources}
          snapshot={data.coverage.snapshot_at}
          company={id}
        />
      </main>
      <FactsDialog
        open={factsOpen}
        opener={factsOpener}
        onDismiss={() => setFactsOpen(false)}
        facts={facts}
        company={id}
      />
    </>
  );
}
