import { useState } from "react";
import type { Profile } from "../../lib/types";
import { sourceLabels, visibleFields } from "../../lib/supplemental";

export type RegistrySection = Profile["sections"][number];

export const sectionLabel = (section: RegistrySection) =>
  sourceLabels[section.id] || section.title;

/** Small enough to stand beside others in the overview. */
function isCompact(section: RegistrySection) {
  if (["deminimis", "eu_projects"].includes(section.id)) return false;
  const fields = section.rows.flatMap((row) => visibleFields(section.id, row));
  return (
    section.rows.length <= 10 &&
    fields.length <= 40 &&
    fields.reduce((length, field) => length + field.value.length, 0) <= 4000
  );
}

/** The registers' records: the small ones together, each large one on its own. */
export function useRegistrySections(sections: RegistrySection[]) {
  const compact = sections.filter(isCompact);
  const separate = sections.filter((section) => !compact.includes(section));
  const options = [
    ...(compact.length
      ? [{ value: "overview", label: "Pamatinformācija" }]
      : []),
    ...separate.map((section) => ({
      value: section.id,
      label: sectionLabel(section),
    })),
  ];
  const [chosen, setChosen] = useState(options[0]?.value || "");
  const active = options.some(({ value }) => value === chosen)
    ? chosen
    : options[0]?.value;
  return {
    compact,
    options,
    active,
    choose: setChosen,
    /** The large register that is open, unless the overview is. */
    selected: separate.find((section) => section.id === active),
  };
}
