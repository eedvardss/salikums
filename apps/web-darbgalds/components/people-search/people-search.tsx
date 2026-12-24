"use client";
import { PersonPreview, ProfessionalPreview } from "../previews/person-preview";
import ScrollResults from "@shared/components/scroll-results";
import { useMarkedRow } from "../workbench/marked-row";
import PaneHeader from "../workbench/pane-header";
import { PaneEmpty, PaneNote } from "../workbench/pane-parts";
import PaneSearch from "../workbench/pane-search";
import { RecordList } from "../workbench/record-list";
import { CompanySections } from "../workbench/section-links";
import Workbench from "../workbench/workbench";
import PersonRow from "./person-row";
import { personHref } from "@shared/components/people-search/person-hit";
import {
  usePersonSearch,
  type PersonSearchHit,
} from "@shared/components/people-search/use-person-search";

/** /people: company roles and professional licences by a person's name. */
export default function PeopleSearch() {
  const search = usePersonSearch();
  const { query, result, loading, searched, error } = search;
  const { items } = result;
  const { marked, rowProps } = useMarkedRow(items.length, query.trim());
  const retryButton = (
    <button type="button" className="button" onClick={search.retry}>
      Mēģināt vēlreiz
    </button>
  );
  return (
    <Workbench
      railLabel="Sadaļas"
      workLabel="Personas"
      rail={<CompanySections current="people" />}
      preview
      side={
        items[marked] && <PersonHitPreview hit={items[marked]} query={query} />
      }
    >
      <PaneSearch
        label="Meklēt personu pēc vārda un uzvārda"
        placeholder="Vārds un uzvārds"
        value={query}
        onChange={search.changeQuery}
        onSubmit={error ? search.retry : undefined}
      />
      <PaneHeader title="Personas" meta={search.status} />
      {error && !items.length && (
        <PaneEmpty failed title="Meklēšana neizdevās" actions={retryButton}>
          {error}
        </PaneEmpty>
      )}
      {!searched && !loading && !error && (
        <PaneEmpty title="Kādu lomu personai ir uzņēmumos">
          Ievadi vārdu un uzvārdu. Atradīsi amatus, līdzdalību un patieso labuma
          guvēju ierakstus Uzņēmumu reģistrā, kā arī profesionālos sertifikātus
          un licences.
        </PaneEmpty>
      )}
      {searched && !loading && !items.length && (
        <PaneEmpty title="Persona nav atrasta">
          Pārbaudi rakstību vai meklē tikai pēc uzvārda.
        </PaneEmpty>
      )}
      {(loading || items.length > 0) && (
        <ScrollResults
          flow
          label="Personu meklēšanas rezultāti"
          initialLoading={loading && !items.length}
          hasMore={search.hasMore}
          loading={loading || search.loadingMore}
          error={items.length ? error : ""}
          onLoadMore={search.loadMore}
        >
          <RecordList>
            {items.map((person, index) => (
              <PersonRow
                key={person.reference}
                person={person}
                query={query}
                rowProps={rowProps(index)}
              />
            ))}
          </RecordList>
        </ScrollResults>
      )}
      {search.capped && (
        <PaneNote>Precizē meklējumu, lai atrastu personu.</PaneNote>
      )}
    </Workbench>
  );
}

function PersonHitPreview({
  hit,
  query,
}: {
  hit: PersonSearchHit;
  query: string;
}) {
  const Preview = "kind" in hit ? ProfessionalPreview : PersonPreview;
  return <Preview reference={hit.reference} href={personHref(hit, query)} />;
}
