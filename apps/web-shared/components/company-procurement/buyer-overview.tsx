import Link from "next/link";
import { number, plural } from "@shared/lib/format";
import { percent } from "@shared/lib/procurement";
import { eurShort } from "@shared/lib/procurement-extras";
import { Block, useFetched } from "@design/company-tab-ui";
import { Ranked } from "@design/company-procurement/ranked-list";
import styles from "@design/company-procurement.module.css";

type BuyerProfile = {
  available: boolean;
  years?: {
    year: number;
    contracts: number;
    amount: number;
    other_currency: number;
  }[];
  since?: number;
  suppliers?: {
    registration_number: string;
    name: string;
    contracts: number;
    amount: number;
    share: number | null;
  }[];
  supplier_count?: number;
  unnamed_suppliers?: { suppliers: number; contracts: number; amount: number };
  /** Multi-supplier contracts (frameworks): counted once, credited to no single supplier. */
  shared_contracts?: { contracts: number; amount: number; suppliers: number };
  recent_amount?: number;
  recent_contracts?: number;
  categories?: { code: string; label: string | null; awards: number }[];
  note?: string;
};

/** What the company buys as a contracting authority: contracts per year, main suppliers, main CPV classes. */
export function BuyerOverview({ company }: { company: string }) {
  const { data } = useFetched<BuyerProfile>(
    `/api/v1/companies/${company}/buyer-profile`,
    "Pasūtītāja pārskatu neizdevās ielādēt.",
  );
  if (!data?.available || (data.recent_contracts ?? 0) < 5) return null;
  const years = data.years || [];
  const peak = Math.max(...years.map((y) => y.amount), 1);
  const unnamed = data.unnamed_suppliers;
  const shared = data.shared_contracts;
  return (
    <Block title="Pasūtītāja pārskats">
      <ul className={styles.years} aria-label="Noslēgtie līgumi pa gadiem">
        {years.map((y) => (
          <li key={y.year}>
            <span className={styles.yearLabel}>{y.year}</span>
            <span className={styles.bar} aria-hidden="true">
              <i
                style={{ width: `${Math.max(2, (y.amount / peak) * 100)}%` }}
              />
            </span>
            <span className={styles.yearValue}>
              {eurShort(y.amount)} · {number(y.contracts)}{" "}
              {plural(y.contracts, "līgums", "līgumi")}
            </span>
          </li>
        ))}
      </ul>
      {data.suppliers && data.suppliers.length > 0 && (
        <>
          <h4 className={styles.subhead}>
            Galvenie piegādātāji · {data.since}–{years.at(-1)?.year}
          </h4>
          <Ranked
            rows={data.suppliers.map((s) => ({
              key: s.registration_number,
              name: (
                <Link href={`/company/${s.registration_number}`}>{s.name}</Link>
              ),
              figure: `${eurShort(s.amount)}${s.share !== null ? ` · ${percent(s.share)}` : ""} · ${number(s.contracts)} ${plural(s.contracts, "līgums", "līgumi")}`,
            }))}
          />
          {unnamed && unnamed.suppliers > 0 && (
            <p className={styles.reason}>
              Vēl {number(unnamed.suppliers)}{" "}
              {plural(unnamed.suppliers, "piegādātājs", "piegādātāji")} ārpus UR
              kopijas · {eurShort(unnamed.amount)}
            </p>
          )}
          {shared && shared.contracts > 0 && (
            <p className={styles.reason}>
              {number(shared.contracts)}{" "}
              {plural(shared.contracts, "līgums", "līgumi")} ar vairākiem
              piegādātājiem · {eurShort(shared.amount)} (nav pieskaitīti
              nevienam piegādātājam)
            </p>
          )}
        </>
      )}
      {data.categories && data.categories.length > 0 && (
        <>
          <h4 className={styles.subhead}>Biežākās jomas (IUB, CPV klase)</h4>
          <ul className={styles.chips}>
            {data.categories.map((c) => (
              <li key={c.code}>
                {c.label || `CPV ${c.code}`} <span>{number(c.awards)}</span>
              </li>
            ))}
          </ul>
        </>
      )}
      {data.note && (
        <details className={styles.how}>
          <summary>Kā aprēķināts</summary>
          <p>{data.note}</p>
        </details>
      )}
    </Block>
  );
}
