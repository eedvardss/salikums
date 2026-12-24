"use client";
import Link from "next/link";
import { ArrowLeft, ArrowLeftRight, LoaderCircle } from "lucide-react";
import type { Profile } from "@shared/lib/types";
import { useCompanyPair } from "@shared/components/company-comparison/use-company-pair";
import { CompanyFacts, ComparisonSources } from "./company-facts";
import { CompanySlot } from "./company-slot";
import { FinancialComparison } from "./financial-comparison";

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
  const { leftId, rightId, compare, pending, kinds, kind, chooseKind } =
    useCompanyPair(left, right);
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
              onKindChange={chooseKind}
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
