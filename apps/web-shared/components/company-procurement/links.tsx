import Link from "next/link";
import type { ReactNode } from "react";
import { ArrowUpRight } from "lucide-react";
import type { TenderBuyer } from "@shared/lib/procurement";

/** A buyer's name, linked to its company page when that page exists. */
export function Buyer({ buyer }: { buyer: TenderBuyer }) {
  const name = buyer.name || "Pasūtītājs ārpus UR kopijas";
  return buyer.linked ? (
    <Link href={`/company/${buyer.registration_number}`}>{name}</Link>
  ) : (
    <span>{name}</span>
  );
}

/** A link to an outside source, opened in a new tab. */
export function Ext({ href, children }: { href: string; children: ReactNode }) {
  return (
    <a href={href} target="_blank" rel="noreferrer">
      {children}
      <ArrowUpRight size={11} aria-hidden="true" />
    </a>
  );
}
