"use client";
import { safeUrl, visibleFields } from "@shared/lib/supplemental";
import {
  sectionLabel,
  useRegistrySections,
  type RegistrySection,
} from "@shared/components/registry/use-registry-sections";
import Select from "@shared/components/select";
import RegistryRecords from "./registry-records";

function isWide(section: RegistrySection) {
  return (
    section.rows.length > 3 ||
    section.rows.some((row) =>
      visibleFields(section.id, row).some((f) => f.value.length > 180),
    )
  );
}
export default function RegistryView({
  sections,
}: {
  sections: RegistrySection[];
}) {
  const { compact, options, active, choose, selected } =
    useRegistrySections(sections);
  const overview = [...compact].sort(
    (a, b) => Number(isWide(a)) - Number(isWide(b)),
  );
  return (
    <>
      <div className="section-title">
        <h2>Reģistra ieraksti</h2>
        {options.length > 1 && (
          <Select
            label="Reģistra skats"
            value={active}
            onValueChange={choose}
            options={options}
          />
        )}
      </div>
      {active === "overview" ? (
        <>
          <div className="registry-overview">
            {overview.map((section) => {
              const wide = isWide(section);
              return (
                <section
                  key={section.id}
                  className={`registry-overview-section${wide ? " registry-overview-wide" : ""}`}
                  aria-labelledby={`registry-heading-${section.id}`}
                >
                  <h3 id={`registry-heading-${section.id}`}>
                    {sectionLabel(section)}
                  </h3>
                  <RegistryRecords section={section} showSource={false} />
                </section>
              );
            })}
          </div>
          <details className="registry-source registry-overview-sources">
            <summary>Par datiem</summary>
            <div>
              {overview.map((section) => {
                const url = safeUrl(section.source);
                return url ? (
                  <a
                    key={section.id}
                    href={url}
                    target="_blank"
                    rel="noreferrer"
                  >
                    {sectionLabel(section)} ↗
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
