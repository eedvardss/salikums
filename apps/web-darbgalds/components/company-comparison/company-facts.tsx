import type { Profile } from "@shared/lib/types";
import { date } from "@shared/lib/format";
import { pairFacts } from "@shared/lib/company-pair";
import { companyInsightName } from "@shared/lib/financial-insights";
import { AboutData } from "@shared/components/company-tab-ui";
import PaneHeader from "../workbench/pane-header";
import { PaneBody } from "../workbench/pane-parts";
import PairTable from "./pair-table";

type Pair = { left: Profile; right: Profile };

/** Register facts of both companies, one row per fact. */
export function CompanyFacts({ left, right }: Pair) {
  return (
    <section>
      <PaneHeader level={2} title="Reģistra dati" />
      <PairTable
        caption="Reģistrācija un publiskie uzņēmumu dati"
        names={[
          companyInsightName(left.company),
          companyInsightName(right.company),
        ]}
        rows={pairFacts.map(([label, value]) => ({
          label,
          values: [value(left), value(right)],
        }))}
      />
    </section>
  );
}

export function ComparisonSources({ left, right }: Pair) {
  return (
    <PaneBody>
      <AboutData>
        {[left, right].map((profile) => (
          <section key={profile.company.registration_number}>
            <h3>{companyInsightName(profile.company)}</h3>
            <p>Datu kopija: {date(profile.coverage.snapshot_at)}</p>
            <ul>
              {profile.sources.map((source, index) => (
                <li key={`${source.name}:${index}`}>
                  <a href={source.url} target="_blank" rel="noreferrer">
                    {source.name}
                  </a>{" "}
                  · {date(source.observed_at)}
                </li>
              ))}
            </ul>
          </section>
        ))}
      </AboutData>
    </PaneBody>
  );
}
