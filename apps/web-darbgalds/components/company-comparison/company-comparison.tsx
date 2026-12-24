"use client";
import { useState } from "react";
import type { Profile } from "@shared/lib/types";
import { useCompanyPair } from "@shared/components/company-comparison/use-company-pair";
import type { ComparisonMetric } from "@shared/lib/comparison";
import { measureLabels } from "@shared/lib/company-pair";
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
import { measures } from "./measures";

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
  const { leftId, rightId, compare, pending, kinds, kind, chooseKind } =
    useCompanyPair(left, right);
  const [metric, setMetric] = useState<ComparisonMetric>("turnover");
  /** The side being chosen; the first empty one to begin with. */
  const [choosing, setChoosing] = useState<0 | 1 | null>(
    !left ? 0 : !right ? 1 : null,
  );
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
            onSwap={() => compare(rightId, leftId)}
          />
          {left && right && choosing === null && kinds.length > 0 && (
            <RailSections
              title="Rādītājs"
              kind="view"
              options={measures.map((key) => ({
                value: key,
                label: measureLabels[key],
              }))}
              value={metric}
              onChange={(key) => setMetric(key as ComparisonMetric)}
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
          exclude={choosing === 0 ? rightId : leftId}
          pending={pending}
          onChoose={(id) =>
            choosing === 0 ? compare(id, rightId) : compare(leftId, id)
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
                onKindChange={chooseKind}
                metric={metric}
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
