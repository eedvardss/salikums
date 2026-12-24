"use client";
import { useRef, useState } from "react";
import { ArrowDown, Printer } from "lucide-react";
import type { Profile } from "@shared/lib/types";
import { companyInsightName } from "@shared/lib/financial-insights";
import { companyTopics } from "@shared/lib/company-topics";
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
import { useCompanyProfile } from "@shared/components/company-profile/use-company-profile";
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
  const { company } = data;
  const id = company.registration_number;
  useRecordCompanyView(id, company.name);
  const explore = useExploreHint();
  const { topic, visited, chooseTopic, topicsRef } = useTopicTabs(
    initialSection,
    explore.dismiss,
  );
  useDetailsFragment(initialSection);
  useTabStripScroll(topicsRef, topic, data);
  const {
    facts,
    selection,
    registerFlags,
    wages,
    minWage,
    comparable,
    reportFocus,
    openReport,
  } = useCompanyProfile(data, (key) => chooseTopic(key, true));
  const { series, selected } = selection;
  const [factsOpen, setFactsOpen] = useState(false);
  const factsOpener = useRef<HTMLElement | null>(null);
  const topics = companyTopics(data);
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
            industryCompare={comparable}
            fundingLink={!!data.funding_count}
          />
          <FinanceSection
            selection={selection}
            wages={wages}
            minWage={minWage}
          />
          <div className="centrs-summary">
            <div className="centrs-summary-main">
              {(selected || registerFlags.length > 0) && (
                <FinancialHighlights
                  selected={selected}
                  flags={registerFlags}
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
