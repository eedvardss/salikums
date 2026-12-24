import type { Profile } from "../../lib/types";
import {
  recentRecords,
  sectionFields,
  visibleFields,
} from "../../lib/supplemental";
import { useShownRows } from "../use-shown-rows";

const proseSections = [
  "area_of_activity",
  "areas_of_activity_of_associations_foundations",
];

/**
 * One register's records, newest first, and how they read best: free text
 * (`prose`), a table of a few columns (`history`) or one list of facts each.
 */
export function useRegistryRecords(section: Profile["sections"][number]) {
  const rows = recentRecords(section.rows);
  const { shown, hasMore, loadMore } = useShownRows(rows, [
    section.id,
    section.rows,
  ]);
  const records = shown.map((row) => ({
    row,
    fields: visibleFields(section.id, row),
  }));
  const columns = (sectionFields[section.id] || []).filter(([key]) =>
    records.some(({ fields }) => fields.some((field) => field.key === key)),
  );
  const prose = proseSections.includes(section.id);
  return {
    records,
    columns,
    prose,
    history:
      !prose && rows.length > 1 && columns.length > 0 && columns.length <= 4,
    hasMore,
    loadMore,
  };
}
