import { number } from "@shared/lib/format";
import {
  roleLabels,
  unlinkedNote,
  type FundingDetail,
} from "@shared/lib/funding";
import type { MoneyTrailState } from "@shared/components/projects/use-money-trail";
import ScrollResults from "@shared/components/scroll-results";
import SourceEntity from "@shared/components/source-entity";
import PaneHeader from "../workbench/pane-header";
import { PaneNote } from "../workbench/pane-parts";
import { RecordList, RecordRow } from "../workbench/record-list";

/** Who takes part: companies first, then organisations the register copy lacks. */
export default function Participants({
  project,
  moneyTrail,
}: {
  project: FundingDetail;
  moneyTrail: MoneyTrailState;
}) {
  const { trail, companies, unlinked } = moneyTrail;
  return (
    <>
      <PaneHeader
        level={2}
        title="Iesaistītie uzņēmumi"
        meta={trail && number(trail.participants.total)}
      />
      <ScrollResults
        flow
        label="Projekta saņēmējs, partneri un izpildītāji"
        hasMore={moneyTrail.hasMore}
        loading={moneyTrail.loading}
        error={moneyTrail.error}
        onLoadMore={moneyTrail.loadMore}
        resetKey={project.id}
      >
        <RecordList>
          {companies.map((company) => (
            <RecordRow
              key={company.registration_number}
              title={company.name}
              href={`/company/${company.registration_number}`}
              aside={roleLabels(company.roles)}
              rowProps={{ "data-row": true }}
            />
          ))}
        </RecordList>
        {trail && !trail.participants.total && (
          <PaneNote>
            Ar UR uzņēmumu reģistra kopiju sasaistītu uzņēmumu nav.
          </PaneNote>
        )}
      </ScrollResults>
      {moneyTrail.capped && (
        <PaneNote>
          Pārējās iesaistītās puses pieejamas CFLA datu avotā.
        </PaneNote>
      )}
      {!unlinked && (
        <PaneNote>
          Iestādes un citas avotā norādītās puses bez UR ieraksta šajā sarakstā
          nav iekļautas.
        </PaneNote>
      )}
      {unlinked && unlinked.total > 0 && (
        <>
          <PaneHeader
            level={2}
            title="Organizācijas bez UR saites"
            meta={number(unlinked.total)}
          />
          <PaneNote>{unlinkedNote}</PaneNote>
          <RecordList>
            {unlinked.items.map((item) => (
              <RecordRow
                key={`${item.identifier}:${item.name ?? ""}`}
                title={<SourceEntity entity={item} />}
                aside={roleLabels(item.roles)}
              />
            ))}
          </RecordList>
          {unlinked.hidden > 0 && (
            <PaneNote>
              Vēl {number(unlinked.hidden)} organizācijas pieejamas CFLA datu
              avotā.
            </PaneNote>
          )}
        </>
      )}
    </>
  );
}
