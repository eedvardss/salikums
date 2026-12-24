import { number } from "@shared/lib/format";
import {
  roleLabels,
  unlinkedParticipants,
  type FundingDetail,
} from "@shared/lib/funding";
import { companiesWithRoles, type MoneyTrail } from "@shared/lib/public-money";
import ScrollResults from "../scroll-results";
import SourceEntity from "@shared/components/source-entity";
import PaneHeader from "../workbench/pane-header";
import { PaneNote } from "../workbench/pane-parts";
import { RecordList, RecordRow } from "../workbench/record-list";

type GrowingTrail = {
  data: MoneyTrail | null;
  loading: boolean;
  error: string;
  loadMore: () => void;
  hasMore: boolean;
  capped: boolean;
};

/** Who takes part: companies first, then organisations the register copy lacks. */
export default function Participants({
  project,
  trail,
}: {
  project: FundingDetail;
  trail: GrowingTrail;
}) {
  // The project already names its participants while the trail loads.
  const companies =
    trail.data?.participants.items || companiesWithRoles(project.participants);
  const unlinked = unlinkedParticipants(project);
  return (
    <>
      <PaneHeader
        level={2}
        title="Iesaistītie uzņēmumi"
        meta={trail.data && number(trail.data.participants.total)}
      />
      <ScrollResults
        flow
        label="Projekta saņēmējs, partneri un izpildītāji"
        hasMore={trail.hasMore}
        loading={trail.loading}
        error={trail.error}
        onLoadMore={trail.loadMore}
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
        {trail.data && !trail.data.participants.total && (
          <PaneNote>
            Ar UR uzņēmumu reģistra kopiju sasaistītu uzņēmumu nav.
          </PaneNote>
        )}
      </ScrollResults>
      {trail.capped && (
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
          <PaneNote>
            Iestādes un citas organizācijas ar avotā publicēto reģistrācijas
            numuru un nosaukumu. Pēc nosaukuma tās ar uzņēmumiem netiek
            sasaistītas.
          </PaneNote>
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
