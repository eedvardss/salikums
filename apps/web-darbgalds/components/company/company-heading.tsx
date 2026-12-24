import type { Profile } from "@shared/lib/types";
import { statusLabel } from "@shared/lib/format";
import contact from "../company-web.module.css";
import { CompanyLogo } from "@shared/components/company-web";
import CopyButton from "@shared/components/copy-button";
import RecordHeader from "../workbench/record-header";
import CompanyActions from "./company-actions";
import styles from "./company-heading.module.css";
import type { Overview } from "./use-overview";

/** The industry with its NACE code; the code list's version is a tooltip. */
function Industry({ company }: { company: Profile["company"] }) {
  if (!company.industry) return null;
  return (
    <span
      title={
        company.industry_classification
          ? `Nosaukums no CSP ${company.industry_classification} vārdnīcas; VID kodam redakciju nenorāda`
          : undefined
      }
    >
      {company.industry_label && `${company.industry_label} · `}NACE{" "}
      {company.industry}
    </span>
  );
}

/** Who the company is, on one line under its name, and what can be done with it. */
export default function CompanyHeading({ overview }: { overview: Overview }) {
  const { company, name, form, id, data } = overview;
  return (
    <RecordHeader
      title={name}
      note={name === company.name ? undefined : form}
      image={
        <CompanyLogo
          url={data.web_presence?.icon_url}
          className={contact.logo}
        />
      }
      actions={<CompanyActions overview={overview} />}
    >
      <span
        className={styles.status}
        data-inactive={company.status !== "active" || undefined}
      >
        {statusLabel(company.status)}
      </span>
      <span className={styles.number}>
        {id}
        <CopyButton value={id} label="Kopēt reģistrācijas numuru" compact />
      </span>
      {data.vat && (
        <span>
          {data.vat.active ? "PVN maksātājs" : "Izslēgts no PVN reģistra"}
        </span>
      )}
      <Industry company={company} />
    </RecordHeader>
  );
}
