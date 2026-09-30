"use client";

import { useEffect, useState } from "react";
import type { Profile } from "@/lib/types";
import { date, money, number } from "@/lib/format";
import {
  numeric,
  recentRecords,
  safeUrl,
  sectionFields,
  textValue,
  visibleFields,
  type Row,
} from "@/lib/supplemental";
import ScrollResults from "./scroll-results";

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
  showSource = true,
}: {
  section: Profile["sections"][number];
  showSource?: boolean;
}) {
  const [shown, setShown] = useState(10);
  useEffect(() => setShown(10), [section.id, section.rows]);
  const rows = recentRecords(section.rows);
  const records = rows
    .slice(0, shown)
    .map((row) => ({ row, fields: visibleFields(section.id, row) }));
  const schema = sectionFields[section.id] || [];
  const columns = schema.filter(([key]) =>
    records.some((r) => r.fields.some((f) => f.key === key)),
  );
  const prose =
    section.id === "area_of_activity" ||
    section.id === "areas_of_activity_of_associations_foundations";
  const history =
    !prose && rows.length > 1 && columns.length > 0 && columns.length <= 4;
  const url = safeUrl(section.source);
  return (
    <div className="registry-records">
      <ScrollResults
        label={section.title}
        hasMore={shown < rows.length}
        onLoadMore={() =>
          setShown((count) => Math.min(count + 10, rows.length))
        }
        resetKey={section.id}
      >
        {history ? (
          <table className="registry-history">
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
                      <td
                        key={key}
                        data-label={label}
                        data-format={field?.format}
                      >
                        {field ? value(field, row) : "—"}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          records.map(({ row, fields }, i) => {
            if (prose)
              return (
                <div className="registry-prose" key={i}>
                  {fields.length ? (
                    fields.map((field) => (
                      <p key={field.key}>{value(field, row)}</p>
                    ))
                  ) : (
                    <p>Detalizēta informācija pieejama avotā.</p>
                  )}
                </div>
              );
            const title =
              section.id === "deminimis"
                ? fields.find((f) => f.key === "program_title")
                : undefined;
            const amount = title
              ? fields.find((f) => f.key === "assigned_amount")
              : undefined;
            const remaining = fields.filter((f) => f !== title && f !== amount);
            return (
              <article key={i} className="registry-entry">
                {title && (
                  <header>
                    <h3>{value(title, row)}</h3>
                    {amount && (
                      <strong aria-label={amount.label}>
                        {value(amount, row)}
                      </strong>
                    )}
                  </header>
                )}
                {fields.length ? (
                  <dl
                    className={`registry-facts${remaining.length <= 3 ? " registry-facts-short" : ""}`}
                  >
                    {remaining.map((field) => (
                      <div key={field.key}>
                        <dt>{field.label}</dt>
                        <dd>{value(field, row)}</dd>
                      </div>
                    ))}
                  </dl>
                ) : (
                  <p className="empty-inline">
                    Detalizēta informācija par šo ierakstu pieejama avotā.
                  </p>
                )}
              </article>
            );
          })
        )}
      </ScrollResults>
      {showSource && url && (
        <details className="registry-source">
          <summary>Par datiem</summary>
          {section.id === "eu_projects" && (
            <p>Finansējuma un līgumu summas nav faktiskie maksājumi.</p>
          )}
          <a href={url} target="_blank" rel="noreferrer">
            Atvērt datu avotu ↗
          </a>
        </details>
      )}
    </div>
  );
}
