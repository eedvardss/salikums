/** The choices beside the open tenders, each with how many tenders it leaves. */
import { onDay } from "./days.ts";
import {
  tenderDueLabels,
  type TenderDue,
  type TenderResults,
} from "./procurement.ts";
import {
  dueWindows,
  tenderValueLabels,
  type TenderFilters,
  type TenderValueFilter,
} from "./tender-filters.ts";

type Choice = {
  value: string;
  label: string;
  title?: string;
  count: number | null;
};

/** Deadline windows; a day picked in the chart joins the list while selected. */
export function dueChoices(
  data: TenderResults | null,
  day: TenderFilters["day"],
): Choice[] {
  const counts = data?.due_counts;
  const choices: Choice[] = [
    {
      value: "",
      label: "Visi",
      count: counts
        ? Object.values(counts).reduce((sum, count) => sum + count, 0)
        : null,
    },
    ...(Object.keys(dueWindows) as TenderDue[]).map((key) => ({
      value: key,
      label: tenderDueLabels[key],
      count: counts?.[key] ?? null,
    })),
  ];
  if (day)
    choices.push({
      value: "day",
      label: onDay(day),
      count: data?.days?.find(({ date }) => date === day)?.total ?? null,
    });
  return choices;
}

export const valueChoices = (data: TenderResults | null): Choice[] => [
  { value: "", label: "Visas", count: null },
  ...(Object.keys(tenderValueLabels) as TenderValueFilter[]).map((key) => ({
    value: key,
    label: tenderValueLabels[key],
    count: data?.value_counts?.[key] ?? null,
  })),
];

/** Largest areas first; the selected one stays listed even without tenders. */
export function areaChoices(
  data: TenderResults | null,
  selected: TenderFilters["cpv"],
): Choice[] {
  const areas = [...(data?.cpv_options || [])].sort(
    (a, b) => b.total - a.total,
  );
  if (selected && !areas.some((area) => area.value === selected))
    areas.unshift({ value: selected, label: null, total: 0 });
  return [
    { value: "", label: "Visas jomas", count: null },
    ...areas.map(({ value, label, total }) => ({
      value,
      label: label || `CPV ${value}`,
      title: `CPV ${value}${label ? ` · ${label}` : ""}`,
      count: total,
    })),
  ];
}
