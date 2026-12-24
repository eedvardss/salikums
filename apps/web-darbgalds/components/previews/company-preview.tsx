"use client";
import type { Profile } from "@shared/lib/types";
import { splitCompanyTitle } from "@shared/lib/company-title";
import { companyInsightName } from "@shared/lib/financial-insights";
import { statusLabel } from "@shared/lib/format";
import { companySignals } from "@shared/lib/signals";
import { individualReports } from "../company/reports";
import YearMatrix from "../company/year-matrix";
import Preview, { PreviewNote } from "./preview";
import SideSection from "../workbench/side-section";
import { usePreviewData } from "./use-preview-data";

const YEARS = 3;

/** The marked company's key facts, before opening it. */
export default function CompanyPreview({ id }: { id: string }) {
  const {
    data: profile,
    current,
    failed,
  } = usePreviewData<Profile>(`/api/v1/companies/${id}`);
  if (failed)
    return (
      <PreviewNote>
        Priekšskatījumu neizdevās ielādēt. Atver uzņēmuma profilu.
      </PreviewNote>
    );
  if (!profile) return <PreviewNote>Ielādē…</PreviewNote>;
  const { company } = profile;
  const reports = individualReports(profile.financials).slice(0, YEARS);
  const signals = companySignals(profile, reports[0], null);
  return (
    <Preview
      title={companyInsightName(company)}
      loading={!current}
      note={
        <>
          <p>
            {[
              splitCompanyTitle(company.name).form,
              company.registration_number,
              statusLabel(company.status),
            ]
              .filter(Boolean)
              .join(" · ")}
          </p>
          <p>{company.address}</p>
          <p>{company.industry_label}</p>
        </>
      }
      open={{
        href: `/company/${company.registration_number}`,
        label: "Atvērt profilu",
      }}
      links={[
        {
          href: `/compare?left=${company.registration_number}`,
          label: "Salīdzināt",
        },
      ]}
    >
      {reports.length > 0 ? (
        <YearMatrix reports={reports} />
      ) : (
        <p>Gada pārskati nav pieejami.</p>
      )}
      <SideSection title="Ieraksti reģistros">
        {signals.length ? (
          <ul>
            {signals.map((signal) => (
              <li key={signal.key}>
                {signal.text} <small>{signal.source}</small>
              </li>
            ))}
          </ul>
        ) : (
          <p>
            Brīdinošu ierakstu UR, VID un PTAC datos nav. Sankciju sarakstus
            pārbaudi profilā.
          </p>
        )}
      </SideSection>
    </Preview>
  );
}
