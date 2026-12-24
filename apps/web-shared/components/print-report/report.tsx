import type { Financial, Profile } from "@shared/lib/types";
import { date, statusLabel } from "@shared/lib/format";
import { companyInsightName } from "@shared/lib/financial-insights";
import { registerHighlights } from "@shared/lib/register-facts";
import { FinanceSection } from "./finance-section";
import { KeyFactsSection } from "./key-facts-section";
import { PeopleSection } from "./people-section";
import { ProcurementSection } from "./procurement-section";
import { RegisterSection } from "./register-section";
import { SanctionsSection } from "./sanctions-section";
import { SourcesSection } from "./sources-section";
import type { LoadedSanctions } from "./use-printing";

export type PrintReportProps = {
  data: Profile;
  facts: [string, string | null | undefined][];
  /** Reports of the selected one's kind and currency, newest first. */
  series: Financial[];
  selected?: Financial;
};

/** The printed page: everything the profile says about a company, in brief. */
export function PrintReport({
  data,
  facts,
  series,
  selected,
  sanctions,
}: PrintReportProps & { sanctions: LoadedSanctions }) {
  const flags = registerHighlights(data.register_facts);
  const snapshot = date(data.coverage.snapshot_at);
  const url = `${window.location.origin}/company/${data.company.registration_number}`;
  return (
    <article className="pr-report" aria-label="Uzņēmuma atskaite drukāšanai">
      <ReportHeader data={data} />
      <section>
        <h2>Rekvizīti</h2>
        <dl className="pr-facts">
          {facts
            .filter(([, value]) => value)
            .map(([label, value]) => (
              <div key={label}>
                <dt>{label}</dt>
                <dd>{value}</dd>
              </div>
            ))}
        </dl>
      </section>
      <FinanceSection selected={selected} series={series} />
      <KeyFactsSection
        data={data}
        flags={flags}
        selected={selected}
        series={series}
        sanctions={sanctions?.available ? sanctions : null}
      />
      <PeopleSection people={data.people} />
      <RegisterSection data={data} flags={flags} />
      {data.sanctions_lists && <SanctionsSection loaded={sanctions} />}
      <ProcurementSection data={data} />
      <SourcesSection data={data} />
      <footer className="pr-footer">
        Salikums · {url} · datu kopija {snapshot} · sagatavots{" "}
        {date(new Date().toISOString())}
      </footer>
    </article>
  );
}

function ReportHeader({ data }: { data: Profile }) {
  const { company, vat } = data;
  return (
    <header className="pr-head">
      <p className="pr-brand">Salikums · uzņēmuma atskaite</p>
      <h1>{companyInsightName(company)}</h1>
      <p className="pr-lead">
        {statusLabel(company.status)} · {company.registration_number}
        {company.legal_form ? ` · ${company.legal_form}` : ""}
        {vat
          ? ` · ${vat.active ? "PVN maksātājs" : "Izslēgts no PVN reģistra"}`
          : ""}
      </p>
      {company.address && <p className="pr-lead">{company.address}</p>}
      {company.industry && (
        <p className="pr-lead">
          {company.industry_label || `NACE ${company.industry}`}
          {company.industry_label ? ` · NACE ${company.industry}` : ""}
        </p>
      )}
    </header>
  );
}
