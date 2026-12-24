"use client";
import { useState } from "react";
import type { Profile } from "@shared/lib/types";
import { safeUrl, sourceLabels, visibleFields } from "@shared/lib/supplemental";
import Select from "@shared/components/select";
import { AboutData, Block, TabTitle } from "@shared/components/company-tab-ui";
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
export default function RegistryView({ sections }: { sections: Section[] }) {
  const compact = sections.filter(isCompact);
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
      <TabTitle
        actions={
          options.length > 1 && (
            <Select
              label="Reģistra skats"
              value={active}
              onValueChange={setChosen}
              options={options}
            />
          )
        }
      >
        Reģistra ieraksti
      </TabTitle>
      {active === "overview" ? (
        <>
          {compact.map((section) => (
            <Block key={section.id} title={label(section)}>
              <RegistryRecords section={section} />
            </Block>
          ))}
          <RegistrySources sections={compact} />
        </>
      ) : (
        selected && (
          <>
            <RegistryRecords key={selected.id} section={selected} />
            <RegistrySources sections={[selected]} />
          </>
        )
      )}
    </>
  );
}

/** Links to the registers the shown records come from. */
function RegistrySources({ sections }: { sections: Section[] }) {
  const linked = sections.filter((section) => safeUrl(section.source));
  if (!linked.length) return null;
  return (
    <AboutData>
      {sections.some(({ id }) => id === "eu_projects") && (
        <p>Finansējuma un līgumu summas nav faktiskie maksājumi.</p>
      )}
      <ul>
        {linked.map((section) => (
          <li key={section.id}>
            <a href={safeUrl(section.source)!} target="_blank" rel="noreferrer">
              {label(section)}
            </a>
          </li>
        ))}
      </ul>
    </AboutData>
  );
}
