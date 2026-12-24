"use client";
import { projectAmountsNote, safeUrl } from "@shared/lib/supplemental";
import {
  sectionLabel,
  useRegistrySections,
  type RegistrySection,
} from "@shared/components/registry/use-registry-sections";
import Select from "@shared/components/select";
import { AboutData, Block, TabTitle } from "@shared/components/company-tab-ui";
import RegistryRecords from "./registry-records";

export default function RegistryView({
  sections,
}: {
  sections: RegistrySection[];
}) {
  const { compact, options, active, choose, selected } =
    useRegistrySections(sections);
  return (
    <>
      <TabTitle
        actions={
          options.length > 1 && (
            <Select
              label="Reģistra skats"
              value={active}
              onValueChange={choose}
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
            <Block key={section.id} title={sectionLabel(section)}>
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
function RegistrySources({ sections }: { sections: RegistrySection[] }) {
  const linked = sections.filter((section) => safeUrl(section.source));
  if (!linked.length) return null;
  return (
    <AboutData>
      {sections.some(({ id }) => id === "eu_projects") && (
        <p>{projectAmountsNote}</p>
      )}
      <ul>
        {linked.map((section) => (
          <li key={section.id}>
            <a href={safeUrl(section.source)!} target="_blank" rel="noreferrer">
              {sectionLabel(section)}
            </a>
          </li>
        ))}
      </ul>
    </AboutData>
  );
}
