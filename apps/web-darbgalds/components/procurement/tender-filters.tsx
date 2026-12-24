"use client";

import Link from "next/link";
import type { useOpenTenders } from "@shared/components/procurement/use-open-tenders";
import { RailChoice, RailContext } from "../workbench/rail";

/** Filters beside the open tenders; for matched tenders, only the way back. */
export default function TenderFilterRail({
  tenders,
}: {
  tenders: ReturnType<typeof useOpenTenders>;
}) {
  const { selection } = tenders;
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
      {selection.buyer && (
        <RailContext
          title="Pasūtītājs"
          clearLabel="Visi pasūtītāji"
          onClear={() => tenders.apply({ buyer: "" })}
        >
          <Link href={`/company/${selection.buyer}`}>{tenders.buyerName}</Link>
        </RailContext>
      )}
      <RailChoice {...tenders.dueChoice} />
      <RailChoice {...tenders.valueChoice} />
      <RailChoice {...tenders.areaChoice} limit={8} />
    </>
  );
}
