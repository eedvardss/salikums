"use client";

import type { Profile } from "@shared/lib/types";
import {
  fieldText,
  type RecordField,
  type Row,
} from "@shared/lib/supplemental";
import { useRegistryRecords } from "@shared/components/registry/use-registry-records";
import ScrollResults from "@shared/components/scroll-results";
import Facts from "./facts";
import table from "./workbench/table.module.css";
import styles from "./registry-records.module.css";

export default function RegistryRecords({
  section,
}: {
  section: Profile["sections"][number];
}) {
  const { records, columns, prose, history, hasMore, loadMore } =
    useRegistryRecords(section);
  return (
    <ScrollResults
      flow
      label={section.title}
      hasMore={hasMore}
      onLoadMore={loadMore}
      resetKey={section.id}
    >
      {history ? (
        <table className={`${table.table} ${table.stacked} ${styles.history}`}>
          <thead>
            <tr>
              {columns.map(([key, label]) => (
                <th key={key} scope="col">
                  {label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {records.map(({ row, fields }, i) => (
              <tr key={i}>
                {columns.map(([key, label]) => {
                  const field = fields.find((f) => f.key === key);
                  return (
                    <td key={key} data-label={label}>
                      {field ? fieldText(field, row) : "—"}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      ) : prose ? (
        <div className={styles.prose}>
          {records.flatMap(({ row, fields }, i) =>
            fields.length ? (
              fields.map((field) => (
                <p key={`${i}:${field.key}`}>{fieldText(field, row)}</p>
              ))
            ) : (
              <p key={i}>Detalizēta informācija pieejama avotā.</p>
            ),
          )}
        </div>
      ) : (
        records.map(({ row, fields }, i) => (
          <Entry key={i} row={row} fields={fields} section={section.id} />
        ))
      )}
    </ScrollResults>
  );
}

/** One record as labels and values; state aid is titled by its programme. */
function Entry({
  row,
  fields,
  section,
}: {
  row: Row;
  fields: RecordField[];
  section: string;
}) {
  if (!fields.length)
    return (
      <p className="empty-inline">
        Detalizēta informācija par šo ierakstu pieejama avotā.
      </p>
    );
  const title =
    section === "deminimis"
      ? fields.find((field) => field.key === "program_title")
      : undefined;
  return (
    <article className={styles.entry}>
      {title && <h3>{fieldText(title, row)}</h3>}
      <Facts
        facts={fields
          .filter((field) => field !== title)
          .map((field) => [field.label, fieldText(field, row)])}
      />
    </article>
  );
}
