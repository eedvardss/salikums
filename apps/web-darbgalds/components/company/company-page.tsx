"use client";
import type { Profile } from "@shared/lib/types";
import { companyTopics } from "@shared/lib/company-topics";
import { TopicContent } from "@shared/components/company-profile/topic-content";
import Workbench from "../workbench/workbench";
import CompanyChecks from "./company-checks";
import CompanyHeading from "./company-heading";
import CompanyOverview from "./company-overview";
import TopicMenu from "./topic-menu";
import styles from "./topic.module.css";
import { useOverview } from "./use-overview";
import { useSection } from "./use-section";

/** Topics whose drawing or table needs the whole width. */
const wideTopics = ["graph", "competitors"];

/** Topics on the left, the open one in the middle, official checks on the right. */
export default function CompanyPage({
  data,
  section,
}: {
  data: Profile;
  section?: string;
}) {
  const { topic, visited, choose, opened } = useSection(section);
  const overview = useOverview(data, choose);
  const { selection, reportFocus } = overview;
  const label = companyTopics(data).find(([key]) => key === topic)?.[1];
  return (
    <Workbench
      lead={<CompanyHeading overview={overview} />}
      rail={<TopicMenu data={data} topic={topic} onChoose={choose} />}
      railLabel="Sadaļas"
      workLabel={label ?? "Pārskats"}
      workKey={opened}
      wide={topic !== null && wideTopics.includes(topic)}
      side={<CompanyChecks overview={overview} />}
      sideLabel="Pārbaudes"
    >
      <div id="details">
        <div hidden={topic !== null}>
          <CompanyOverview overview={overview} />
        </div>
        {visited.map((key) => (
          <div key={key} hidden={key !== topic} className={styles.topic}>
            <TopicContent
              topicKey={key}
              data={data}
              reportType={selection.type}
              reports={selection.reports}
              reportFocus={reportFocus}
            />
          </div>
        ))}
      </div>
    </Workbench>
  );
}
