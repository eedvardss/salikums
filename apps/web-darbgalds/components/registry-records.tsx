"use client";

import type { Profile } from "@shared/lib/types";
import { date, money, number } from "@shared/lib/format";
import {
  numeric,
  recentRecords,
  sectionFields,
  textValue,
  visibleFields,
  type Row,
} from "@shared/lib/supplemental";
import Facts from "./facts";
import ScrollResults from "./scroll-results";
import { useShownRows } from "@shared/components/use-shown-rows";
import table from "./workbench/table.module.css";
import styles from "./registry-records.module.css";

type Field = ReturnType<typeof visibleFields>[number];
function value(field: Field, row: Row) {
  return field.format === "date"
    ? date(field.value)
    : field.format === "eur"
      ? money(numeric(field.value))
      : field.format === "money"
        ? money(numeric(field.value), textValue(row.currency) || "")
        : field.format === "number"
          ? number(numeric(field.value), 2)
          : field.value;
}
export default function RegistryRecords({
  section,
}: {
  section: Profile["sections"][number];
}) {
  const rows = recentRecords(section.rows);
  const { shown, hasMore, loadMore } = useShownRows(rows, [
    section.id,
    section.rows,
  ]);
  const records = shown.map((row) => ({
    row,
    fields: visibleFields(section.id, row),
  }));
  const schema = sectionFields[section.id] || [];
  const columns = schema.filter(([key]) =>
    records.some((r) => r.fields.some((f) => f.key === key)),
  );
  const prose =
    section.id === "area_of_activity" ||
    section.id === "areas_of_activity_of_associations_foundations";
  const history =
    !prose && rows.length > 1 && columns.length > 0 && columns.length <= 4;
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
                      {field ? value(field, row) : "—"}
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
                <p key={`${i}:${field.key}`}>{value(field, row)}</p>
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
  fields: Field[];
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
      {title && <h3>{value(title, row)}</h3>}
      <Facts
        facts={fields
          .filter((field) => field !== title)
          .map((field) => [field.label, value(field, row)])}
      />
    </article>
  );
}
