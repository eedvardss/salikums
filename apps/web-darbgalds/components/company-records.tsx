"use client";

import { number } from "@shared/lib/format";
import {
  RecordItem,
  RecordSource,
} from "@shared/components/company-records/record-item";
import {
  RecordNotes,
  recordsIntro,
} from "@shared/components/company-records/record-notes";
import { useCompanyRecords } from "@shared/components/company-records/use-company-records";
import {
  AboutData,
  Block,
  Empty,
  Status,
  TabTitle,
  tab,
} from "@shared/components/company-tab-ui";
import styles from "@/design/company-records.module.css";

/** Official decisions, lists, complaints and statuses held under this number. */
export default function CompanyRecords({ company }: { company: string }) {
  const { data, error, retry, loading, groups, total } =
    useCompanyRecords(company);
  return (
    <section aria-labelledby="records-title" aria-busy={loading}>
      <TabTitle id="records-title" meta={data?.available && total}>
        Lēmumi un statusi
      </TabTitle>
      {loading && <Status loading="Ielādējam datus…" />}
      {error && <Status error={error} onRetry={retry} />}
      {data && !data.available && <Empty>Šie dati vēl nav importēti.</Empty>}
      {data?.available && (
        <>
          {groups.length ? (
            groups.map(({ family, title, items, source }) => (
              <Block
                key={family}
                title={title}
                aside={items.length > 1 ? number(items.length) : undefined}
              >
                <ul className={`${tab.list} ${styles.items}`}>
                  {items.map((item) => (
                    <RecordItem key={item.id} item={item} />
                  ))}
                </ul>
                <RecordSource source={source} />
              </Block>
            ))
          ) : (
            <Empty>
              Importētajos sarakstos ar šo reģistrācijas numuru ierakstu nav.
            </Empty>
          )}
          <AboutData>
            <p>{recordsIntro}</p>
            <RecordNotes {...data} />
          </AboutData>
        </>
      )}
    </section>
  );
}
