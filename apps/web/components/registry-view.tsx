"use client";
import { useState } from "react";
import type { Profile } from "@shared/lib/types";
import { safeUrl, sourceLabels, visibleFields } from "@shared/lib/supplemental";
import Select from "@shared/components/select";
import RegistryRecords from "./registry-records";

type Section = Profile["sections"][number];
const label = (s: Section) => sourceLabels[s.id] || s.title;
function isCompact(section: Section) {
  if (["deminimis", "eu_projects"].includes(section.id)) return false;
  const fields = section.rows.flatMap((row) => visibleFields(section.id, row));
  return (
    section.rows.length <= 10 &&
    fields.length <= 40 &&
    fields.reduce((n, f) => n + f.value.length, 0) <= 4000
  );
}
function isWide(section: Section) {
  return (
    section.rows.length > 3 ||
    section.rows.some((row) =>
      visibleFields(section.id, row).some((f) => f.value.length > 180),
    )
  );
}
export default function RegistryView({ sections }: { sections: Section[] }) {
  const compact = sections
    .filter(isCompact)
    .sort((a, b) => Number(isWide(a)) - Number(isWide(b)));
  const separate = sections.filter((s) => !compact.includes(s));
  const options = [
    ...(compact.length
      ? [{ value: "overview", label: "Pamatinformācija" }]
      : []),
    ...separate.map((s) => ({ value: s.id, label: label(s) })),
  ];
  const [chosen, setChosen] = useState(options[0]?.value || "");
  const active = options.some((o) => o.value === chosen)
    ? chosen
    : options[0]?.value;
  const selected = separate.find((s) => s.id === active);
  return (
    <>
      <div className="section-title">
        <h2>Reģistra ieraksti</h2>
        {options.length > 1 && (
          <Select
            label="Reģistra skats"
            value={active}
            onValueChange={setChosen}
            options={options}
          />
        )}
      </div>
      {active === "overview" ? (
        <>
          <div className="registry-overview">
            {compact.map((section) => {
              const wide = isWide(section);
              return (
                <section
                  key={section.id}
                  className={`registry-overview-section${wide ? " registry-overview-wide" : ""}`}
                  aria-labelledby={`registry-heading-${section.id}`}
                >
                  <h3 id={`registry-heading-${section.id}`}>
                    {label(section)}
                  </h3>
                  <RegistryRecords section={section} showSource={false} />
                </section>
              );
            })}
          </div>
          <details className="registry-source registry-overview-sources">
            <summary>Par datiem</summary>
            <div>
              {compact.map((section) => {
                const url = safeUrl(section.source);
                return url ? (
                  <a
                    key={section.id}
                    href={url}
                    target="_blank"
                    rel="noreferrer"
                  >
                    {label(section)} ↗
                  </a>
                ) : null;
              })}
            </div>
          </details>
        </>
      ) : (
        selected && <RegistryRecords key={selected.id} section={selected} />
      )}
    </>
  );
}
