"use client";

import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { onDay } from "@shared/lib/days";
import {
  tenderDueLabels,
  type TenderDue,
  type TenderResults,
} from "@shared/lib/procurement";
import {
  dueWindows,
  noTenderFilters,
  tenderValueLabels,
  type TenderFilters,
  type TenderValueFilter,
} from "@shared/lib/tender-filters";
import { Facet, RailContext, RailLinks, RailSearch } from "./section-ui";

type RailProps = {
  selection: TenderFilters;
  /** The search text being typed. */
  q: string;
  onSearch: (text: string) => void;
  onApply: (changes: Partial<TenderFilters>) => void;
  onReset: (filters: TenderFilters) => void;
  data: TenderResults | null;
  cpvOptions: TenderResults["cpv_options"];
};

/** Filters beside the open tenders; for matched tenders, only the way back. */
export default function OpenTendersRail(props: RailProps) {
  const { selection, onApply, data } = props;
  if (selection.for)
    return (
      <RailContext
        title="Atbilst uzņēmuma pieredzei"
        clearLabel="Visi atvērtie konkursi"
        onClear={() => props.onReset(noTenderFilters)}
      >
        <Link href={`/company/${selection.for}?section=contracts#details`}>
          Uzņēmuma iepirkumi
        </Link>
      </RailContext>
    );
  return (
    <>
      <RailSearch
        label="Meklēt atvērtos konkursus"
        placeholder="Iepirkums, pasūtītājs, numurs"
        value={props.q}
        onChange={props.onSearch}
      />
      {selection.buyer && (
        <RailContext
          title="Pasūtītājs"
          clearLabel="Visi pasūtītāji"
          onClear={() => onApply({ buyer: "" })}
        >
          <Link href={`/company/${selection.buyer}`}>
            {buyerName(data, selection.buyer) || selection.buyer}
          </Link>
        </RailContext>
      )}
      <DeadlineFacet selection={selection} data={data} onApply={onApply} />
      <CpvFacet
        value={selection.cpv}
        options={props.cpvOptions}
        onApply={onApply}
      />
      <Facet
        title="Paredzamā līgumcena"
        value={selection.value}
        onChange={(value) =>
          onApply({ value: value as TenderValueFilter | "" })
        }
        options={[
          { value: "", label: "Visas", count: null },
          ...(Object.keys(tenderValueLabels) as TenderValueFilter[]).map(
            (key) => ({
              value: key,
              label: tenderValueLabels[key],
              count: data?.value_counts?.[key] ?? null,
            }),
          ),
        ]}
      />
      <RailLinks>
        <Link href="/procurement/market">
          Tirgus pa CPV jomām <ArrowRight size={13} aria-hidden="true" />
        </Link>
        <Link href="/projects/opportunities">
          Plānotie iepirkumi (CFLA) <ArrowRight size={13} aria-hidden="true" />
        </Link>
      </RailLinks>
    </>
  );
}

const buyerName = (data: TenderResults | null, registrationNumber: string) =>
  data?.buyer?.name ||
  data?.items.find(
    (item) => item.buyer.registration_number === registrationNumber,
  )?.buyer.name;

/** Deadline windows; a day picked in the chart joins the list while selected. */
function DeadlineFacet({
  selection,
  data,
  onApply,
}: Pick<RailProps, "selection" | "data" | "onApply">) {
  const { day, due } = selection;
  const counts = data?.due_counts;
  const options = [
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
    options.push({
      value: "day",
      label: onDay(day),
      count: data?.days?.find(({ date }) => date === day)?.total ?? null,
    });
  return (
    <Facet
      title="Iesniegšanas termiņš"
      value={day ? "day" : due}
      onChange={(value) =>
        value !== "day" && onApply({ due: value as TenderDue | "", day: "" })
      }
      options={options}
    />
  );
}

function CpvFacet({
  value,
  options,
  onApply,
}: {
  value: string;
  options: TenderResults["cpv_options"];
  onApply: RailProps["onApply"];
}) {
  return (
    <Facet
      title="CPV joma"
      value={value}
      onChange={(cpv) => onApply({ cpv })}
      limit={8}
      moreLabel={`Visas jomas (${options.length})`}
      options={[
        { value: "", label: "Visas jomas", count: null },
        ...options.map((option) => ({
          value: option.value,
          label: option.label || `CPV ${option.value}`,
          title: `CPV ${option.value}${option.label ? ` · ${option.label}` : ""}`,
          count: option.total,
        })),
      ]}
    />
  );
}
