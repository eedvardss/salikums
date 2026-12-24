import type { ReactNode } from "react";
import { onPlainClick } from "@shared/lib/plain-click";
import { ProfileSources } from "../company-profile/profile-sources";
import contact from "../company-web.module.css";
import { CompanyContacts } from "@shared/components/company-web";
import { AltmanIndicator } from "../risk-indicator/altman-indicator";
import SideSection from "../workbench/side-section";
import SignalItems, { signalsSentence } from "./signal-items";
import type { Overview } from "./use-overview";

/** What to be aware of and how to reach the company, beside every topic. */
export default function CompanyChecks({ overview }: { overview: Overview }) {
  const { company, altman, data, id, openTopic, openReport } = overview;
  const reachable =
    data.web_presence?.website || data.web_presence?.phones?.length;
  return (
    <>
      <SideSection title="Ieraksti reģistros">
        <p>{signalsSentence(overview)}</p>
        <SignalItems overview={overview} />
      </SideSection>
      {altman && (
        <SideSection title="Statistiskais rādītājs">
          <AltmanIndicator altman={altman} onOpenReport={openReport} />
        </SideSection>
      )}
      {(company.address || reachable) && (
        <SideSection title="Adrese un kontakti">
          {company.address && (
            <p>
              <TopicLink topic="address" onOpen={openTopic}>
                {company.address}
              </TopicLink>
            </p>
          )}
          <CompanyContacts
            presence={data.web_presence}
            className={contact.contacts}
          />
        </SideSection>
      )}
      <EntryPoints overview={overview} />
      <SideSection title="Datu avoti un aktualitāte">
        <ProfileSources
          sources={data.sources}
          snapshot={data.coverage.snapshot_at}
          company={id}
        />
      </SideSection>
    </>
  );
}

function TopicLink({
  topic,
  onOpen,
  children,
}: {
  topic: string;
  onOpen: (key: string) => void;
  children: ReactNode;
}) {
  return (
    <a
      href={`?section=${topic}#details`}
      onClick={(event) => onPlainClick(event, () => onOpen(topic))}
    >
      {children}
    </a>
  );
}

/** The two questions people ask next, when there is data to answer them. */
function EntryPoints({ overview }: { overview: Overview }) {
  const { comparable, data, openTopic } = overview;
  if (!comparable && !data.funding_count) return null;
  return (
    <SideSection title="Skaties tālāk">
      {comparable && (
        <p>
          <TopicLink topic="competitors" onOpen={openTopic}>
            Salīdzināt ar nozari
          </TopicLink>
        </p>
      )}
      {data.funding_count ? (
        <p>
          <TopicLink topic="funding" onOpen={openTopic}>
            Sekot publiskajai naudai
          </TopicLink>
        </p>
      ) : null}
    </SideSection>
  );
}
