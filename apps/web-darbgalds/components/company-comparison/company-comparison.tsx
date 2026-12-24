"use client";
import { useState, useTransition } from "react";
import { useRouter } from "next/navigation";
import type { Profile } from "@shared/lib/types";
import { comparisonKinds, comparisonUrl } from "@shared/lib/comparison";
import { companyInsightName } from "@shared/lib/financial-insights";
import PaneHeader from "../workbench/pane-header";
import { PaneEmpty } from "../workbench/pane-parts";
import { RailSections } from "../workbench/rail";
import { CompanySections } from "../workbench/section-links";
import Workbench from "../workbench/workbench";
import { CompanyFacts, ComparisonSources } from "./company-facts";
import { CompanyPicker } from "./company-picker";
import { ChosenCompanies } from "./chosen-companies";
import { FinancialComparison } from "./financial-comparison";
import { measures, type MeasureKey } from "./measures";

/** Two companies side by side: who and what on the left, the figures beside it. */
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
  const [measure, setMeasure] = useState<MeasureKey>("turnover");
  /** The side being chosen; the first empty one to begin with. */
  const [choosing, setChoosing] = useState<0 | 1 | null>(
    !left ? 0 : !right ? 1 : null,
  );
  const ids = [left, right].map(
    (profile) => profile?.company.registration_number,
  );
  const open = (a?: string, b?: string) =>
    startTransition(() => router.push(comparisonUrl(a, b), { scroll: false }));

  return (
    <Workbench
      railLabel="Uzņēmumi"
      workLabel={choosing === null ? "Salīdzinājums" : "Izvēle"}
      workKey={`${choosing}`}
      rail={
        <>
          <CompanySections current="compare" />
          <ChosenCompanies
            profiles={[left, right]}
            errors={errors}
            choosing={choosing}
            pending={pending}
            onChoose={setChoosing}
            onSwap={() => open(ids[1], ids[0])}
          />
          {left && right && choosing === null && kinds.length > 0 && (
            <RailSections
              title="Rādītājs"
              kind="view"
              options={measures.map(({ key, label }) => ({
                value: key,
                label,
              }))}
              value={measure}
              onChange={(key) => setMeasure(key as MeasureKey)}
            />
          )}
        </>
      }
    >
      {choosing !== null ? (
        <CompanyPicker
          key={choosing}
          title={
            choosing === 0
              ? "Izvēlies pirmo uzņēmumu"
              : "Izvēlies otro uzņēmumu"
          }
          exclude={ids[1 - choosing]}
          pending={pending}
          onChoose={(id) =>
            choosing === 0 ? open(id, ids[1]) : open(ids[0], id)
          }
          onCancel={left && right ? () => setChoosing(null) : undefined}
        />
      ) : (
        left &&
        right && (
          <div aria-busy={pending}>
            {kinds.length ? (
              <FinancialComparison
                left={left}
                right={right}
                kind={kind}
                kinds={kinds}
                onKindChange={setKind}
                measureKey={measure}
              />
            ) : (
              <>
                <PaneHeader
                  title={`${companyInsightName(left.company)} un ${companyInsightName(right.company)}`}
                />
                <PaneEmpty title="Finanšu datu nav">
                  Šiem uzņēmumiem finanšu pārskati nav pieejami.
                </PaneEmpty>
              </>
            )}
            <CompanyFacts left={left} right={right} />
            <ComparisonSources left={left} right={right} />
          </div>
        )
      )}
    </Workbench>
  );
}
