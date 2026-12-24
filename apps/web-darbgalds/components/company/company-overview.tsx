"use client";
import { useState } from "react";
import { metricLabel } from "@shared/components/company-profile/finance-metrics";
import { Trend } from "../company-profile/finance-trend";
import CompanyWages from "../company-wages";
import Facts from "../facts";
import FinancialHighlights from "@shared/components/financial-highlights";
import IncomeSankey from "@shared/components/income-sankey";
import Switch from "../switch";
import PaneHeader from "../workbench/pane-header";
import { PaneBody, PaneNote } from "../workbench/pane-parts";
import {
  matrixRowsWithWages,
  yearChange,
  type MatrixMetric,
} from "./matrix-rows";
import ReportChoice from "./report-choice";
import type { Overview } from "./use-overview";
import YearMatrix from "./year-matrix";

const YEARS = 6;

type ChartView = "trend" | "breakdown";

/** The key figures by year, one of them as a chart, and what stands out. */
export default function CompanyOverview({ overview }: { overview: Overview }) {
  const { selected, series, wages, registerFlags } = overview;
  const [metric, setMetric] = useState<MatrixMetric>("turnover");
  const [view, setView] = useState<ChartView>("trend");
  if (!selected) return <WithoutReports overview={overview} />;
  return (
    <>
      <PaneHeader title="Rādītāji" meta="UR gada pārskats">
        <ReportChoice overview={overview} />
      </PaneHeader>
      <YearMatrix
        reports={shownReports(overview)}
        rows={matrixRowsWithWages(wages, selected.year)}
        currentId={selected.id}
        change={yearChange(selected, overview.previous)}
        choice={{
          metric,
          onMetric: (key) => {
            setMetric(key);
            setView("trend");
          },
          onYear: overview.selection.chooseYear,
        }}
      />
      <PaneHeader
        title={
          metric === "wages"
            ? "Vidējā bruto alga, aplēse"
            : view === "breakdown"
              ? `Ieņēmumi un izmaksas, ${selected.year}`
              : metricLabel(metric)
        }
      >
        {metric !== "wages" && (
          <Switch
            label="Finanšu grafika veids"
            value={view}
            onChange={setView}
            options={[
              { value: "trend", label: "Dinamika" },
              { value: "breakdown", label: "Sadalījums" },
            ]}
          />
        )}
      </PaneHeader>
      <PaneBody>
        {metric === "wages" ? (
          <CompanyWages
            wages={wages}
            year={selected.year}
            minWage={overview.minWage}
          />
        ) : view === "breakdown" ? (
          <IncomeSankey report={selected} />
        ) : (
          <Trend reports={series} metric={metric} selected={selected} />
        )}
      </PaneBody>
      <FinancialHighlights
        selected={selected}
        flags={registerFlags}
        reports={series}
        onOpenReport={overview.openReport}
        onOpenRecords={() => overview.openTopic("records")}
      />
    </>
  );
}

/** The newest years, always with the chosen one among them. */
function shownReports({ series, selected }: Overview) {
  const newest = series.slice(0, YEARS);
  return !selected || newest.includes(selected)
    ? newest
    : [...newest.slice(0, YEARS - 1), selected];
}

/** No annual report to show: the register's facts, and wages when VID has them. */
function WithoutReports({ overview }: { overview: Overview }) {
  const { facts, wages, minWage, registerFlags } = overview;
  return (
    <>
      <PaneHeader title="Reģistra dati" />
      <PaneNote>Gada pārskati šajā datu kopijā nav pieejami.</PaneNote>
      <PaneBody>
        <Facts facts={facts.filter(([, value]) => value !== "—")} />
      </PaneBody>
      {(wages.latest || wages.history.length > 0) && (
        <>
          <PaneHeader title="Vidējā bruto alga, aplēse" />
          <PaneBody>
            <CompanyWages wages={wages} minWage={minWage} />
          </PaneBody>
        </>
      )}
      {registerFlags.length > 0 && (
        <FinancialHighlights
          flags={registerFlags}
          reports={[]}
          onOpenReport={overview.openReport}
          onOpenRecords={() => overview.openTopic("records")}
        />
      )}
    </>
  );
}
