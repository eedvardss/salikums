"use client";

import Link from "next/link";
import { ArrowRight } from "lucide-react";
import type { useOpenTenders } from "@shared/components/procurement/use-open-tenders";
import { Facet, RailContext, RailLinks, RailSearch } from "./section-ui";

/** Filters beside the open tenders; for matched tenders, only the way back. */
export default function OpenTendersRail({
  tenders,
}: {
  tenders: ReturnType<typeof useOpenTenders>;
}) {
  const { selection, areaChoice } = tenders;
  if (selection.for)
    return (
      <RailContext
        title="Atbilst uzņēmuma pieredzei"
        clearLabel="Visi atvērtie konkursi"
        onClear={tenders.clear}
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
        value={tenders.q}
        onChange={tenders.edit}
      />
      {selection.buyer && (
        <RailContext
          title="Pasūtītājs"
          clearLabel="Visi pasūtītāji"
          onClear={() => tenders.apply({ buyer: "" })}
        >
          <Link href={`/company/${selection.buyer}`}>{tenders.buyerName}</Link>
        </RailContext>
      )}
      <Facet {...tenders.dueChoice} />
      <Facet
        {...areaChoice}
        limit={8}
        moreLabel={`Visas jomas (${areaChoice.options.length - 1})`}
      />
      <Facet {...tenders.valueChoice} />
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
