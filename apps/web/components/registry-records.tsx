"use client";

import type { Profile } from "@shared/lib/types";
import {
  fieldText,
  projectAmountsNote,
  safeUrl,
} from "@shared/lib/supplemental";
import { useRegistryRecords } from "@shared/components/registry/use-registry-records";
import ScrollResults from "@shared/components/scroll-results";

export default function RegistryRecords({
  section,
  showSource = true,
}: {
  section: Profile["sections"][number];
  showSource?: boolean;
}) {
  const { records, columns, prose, history, hasMore, loadMore } =
    useRegistryRecords(section);
  const url = safeUrl(section.source);
  return (
    <div className="registry-records">
      <ScrollResults
        label={section.title}
        hasMore={hasMore}
        onLoadMore={loadMore}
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
                        {field ? fieldText(field, row) : "—"}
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
                      <p key={field.key}>{fieldText(field, row)}</p>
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
                    <h3>{fieldText(title, row)}</h3>
                    {amount && (
                      <strong aria-label={amount.label}>
                        {fieldText(amount, row)}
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
                        <dd>{fieldText(field, row)}</dd>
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
          {section.id === "eu_projects" && <p>{projectAmountsNote}</p>}
          <a href={url} target="_blank" rel="noreferrer">
            Atvērt datu avotu ↗
          </a>
        </details>
      )}
    </div>
  );
}
