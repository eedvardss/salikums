"use client";
import { useState, useTransition } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowLeft, ArrowLeftRight, LoaderCircle } from "lucide-react";
import type { Profile } from "@shared/lib/types";
import { comparisonKinds, comparisonUrl } from "@shared/lib/comparison";
import {
  CompanyFacts,
  ComparisonSources,
} from "./company-comparison/company-facts";
import { CompanySlot } from "./company-comparison/company-slot";
import { FinancialComparison } from "./company-comparison/financial-comparison";

/** "Salīdzinājums": two companies side by side, each chosen in its own slot. */
export default function CompanyComparison({
  left,
  right,
  errors,
}: {
  left: Profile | null;
  right: Profile | null;
  errors: [string, string];
}) {
  const router = useRouter();
  const [pending, startTransition] = useTransition();
  const { kinds, preferred } = comparisonKinds(
    left?.financials || [],
    right?.financials || [],
  );
  const [selectedKind, setKind] = useState(preferred);
  const kind = kinds.includes(selectedKind) ? selectedKind : preferred;
  const leftId = left?.company.registration_number;
  const rightId = right?.company.registration_number;
  const compare = (nextLeft?: string, nextRight?: string) =>
    startTransition(() =>
      router.push(comparisonUrl(nextLeft, nextRight), { scroll: false }),
    );
  return (
    <main id="main" className="profile compare-page">
      <nav className="profile-breadcrumb" aria-label="Atpakaļ">
        <Link href={leftId ? `/company/${leftId}` : "/"}>
          <ArrowLeft size={15} />
          {left ? "Atpakaļ uz uzņēmumu" : "Uzņēmumu meklēšana"}
        </Link>
      </nav>
      <div className="compare-title">
        <h1>Salīdzinājums</h1>
        {left && right && (
          <button
            type="button"
            className="compare-action compare-swap"
            aria-label="Samainīt uzņēmumus vietām"
            title="Samainīt uzņēmumus vietām"
            disabled={pending}
            onClick={() => compare(rightId, leftId)}
          >
            <ArrowLeftRight size={15} />
          </button>
        )}
      </div>
      <div className="compare-slots">
        <CompanySlot
          profile={left}
          exclude={rightId}
          onChoose={(id) => compare(id, rightId)}
          index={1}
          error={errors[0]}
          pending={pending}
        />
        <CompanySlot
          profile={right}
          exclude={leftId}
          onChoose={(id) => compare(leftId, id)}
          index={2}
          error={errors[1]}
          pending={pending}
        />
      </div>
      {pending && (
        <p className="loading-inline" role="status">
          <LoaderCircle className="spin" size={15} />
          Ielādē salīdzinājumu…
        </p>
      )}
      {left && right && (
        <div
          aria-busy={pending}
          className={pending ? "comparison-pending" : ""}
        >
          {kinds.length ? (
            <FinancialComparison
              key={`${kind}-${leftId}-${rightId}`}
              left={left}
              right={right}
              kind={kind}
              kinds={kinds}
              onKindChange={setKind}
            />
          ) : (
            <p className="empty-inline">
              Šiem uzņēmumiem finanšu pārskati nav pieejami.
            </p>
          )}
          <CompanyFacts left={left} right={right} />
          <ComparisonSources left={left} right={right} />
        </div>
      )}
    </main>
  );
}
