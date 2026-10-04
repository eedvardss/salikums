"use client";
import { MapInfoItem } from "./map-info";
import Link from "next/link";
import { useEffect, useState } from "react";
import type { PropertyFeature } from "@/lib/map-property-context";
import styles from "./map-property-values.module.css";

type Company = {
  registration_number: string;
  name: string;
  status: string;
  address: string;
  employees: number | null;
  year: number | null;
};
type Result = {
  kind: string;
  reference: string;
  total: number;
  active: number;
  items: Company[];
  nextOffset: number | null;
  addressCount: number;
  employees: {
    total: number | null;
    year: number | null;
    covered: number;
    eligible: number;
  };
  source: { addressesImportedAt: string; companiesObservedAt: string | null };
};
const number = new Intl.NumberFormat("lv-LV", { maximumFractionDigits: 1 });
export default function MapPropertyCompanies({
  feature,
}: {
  feature: PropertyFeature;
}) {
  const { kind, reference } = feature.properties;
  const key = `${kind}/${reference}`;
  const [state, setState] = useState<{
    key: string;
    data?: Result;
    error?: boolean;
  }>({ key });
  const [attempt, setAttempt] = useState(0);
  const [offset, setOffset] = useState(0);
  const [expanded, setExpanded] = useState(false);
  useEffect(() => {
    setOffset(0);
    setExpanded(false);
  }, [key]);
  useEffect(() => {
    const controller = new AbortController();
    let active = true;
    const timeout = window.setTimeout(() => controller.abort(), 15000);
    setState({ key });
    fetch(`/api/v1/map/property-context/${key}/companies?offset=${offset}`, {
      signal: controller.signal,
    })
      .then(async (response) => {
        if (!response.ok) throw new Error("Companies unavailable");
        const data: Result = await response.json();
        if (
          data.kind !== kind ||
          data.reference !== reference ||
          !Array.isArray(data.items) ||
          !data.employees
        )
          throw new Error("Invalid property companies");
        if (active) setState({ key, data });
      })
      .catch(() => {
        if (active) setState({ key, error: true });
      })
      .finally(() => window.clearTimeout(timeout));
    return () => {
      active = false;
      controller.abort();
      window.clearTimeout(timeout);
    };
  }, [key, kind, reference, offset, attempt]);
  const current = state.key === key ? state : { key };
  const data = current.data;
  if (current.error)
    return (
      <p className={styles.error}>
        Uzņēmumu dati nav pieejami.{" "}
        <button onClick={() => setAttempt((n) => n + 1)}>
          Mēģināt vēlreiz
        </button>
      </p>
    );
  if (!data)
    return (
      <p className={styles.note} role="status">
        Ielādē reģistrētos uzņēmumus…
      </p>
    );
  if (!data.total)
    return (
      <p className={styles.note}>
        {data.addressCount
          ? "Saistītajās adresēs nav atrasti reģistrēti uzņēmumi."
          : "Šim objektam nav piesaistīta reģistra adrese."}
      </p>
    );
  const employees = data.employees;
  const items = expanded ? data.items : data.items.slice(0, 3);
  return (
    <section
      className={styles.section}
      aria-label="Objektā reģistrētie uzņēmumi"
    >
      <h2>
        {kind === "buildings"
          ? "Uzņēmumi ēkas adresēs"
          : "Uzņēmumi zemes adresēs"}
      </h2>
      <dl className={styles.businessStats}>
        <div>
          <dt>Reģistrēti uzņēmumi</dt>
          <dd>{number.format(data.total)}</dd>
          <small>{data.active} aktīvi</small>
        </div>
        {employees.total != null && (
          <div>
            <dt>Darbinieki uzņēmumos</dt>
            <dd>{number.format(employees.total)}</dd>
            <small>
              {employees.year} · {employees.covered}/{employees.eligible} aktīvo
              uzņēmumu pārskati
            </small>
          </div>
        )}
      </dl>
      <ul className={styles.companyList}>
        {items.map((company) => (
          <li key={company.registration_number}>
            <Link href={`/company/${company.registration_number}`}>
              <strong>{company.name}</strong>
              <small>
                {company.status === "active" ? "Aktīvs" : "Neaktīvs"} ·{" "}
                {company.registration_number}
              </small>
            </Link>
            {expanded && <small>{company.address}</small>}
          </li>
        ))}
      </ul>
      {data.items.length > 3 && (
        <button
          className={styles.more}
          aria-expanded={expanded}
          onClick={() => setExpanded((v) => !v)}
        >
          {expanded ? "Rādīt mazāk" : `Skatīt uzņēmumus · ${data.total}`}
        </button>
      )}
      {expanded && (offset > 0 || data.nextOffset !== null) && (
        <nav aria-label="Uzņēmumu lapas" className={styles.pagination}>
          <button
            disabled={!offset}
            onClick={() => setOffset((n) => Math.max(0, n - 30))}
          >
            Iepriekšējie
          </button>
          <span>
            {offset + 1}–{offset + data.items.length} / {data.total}
          </span>
          <button
            disabled={data.nextOffset === null}
            onClick={() => setOffset(data.nextOffset!)}
          >
            Nākamie
          </button>
        </nav>
      )}
      <MapInfoItem title="Uzņēmumi un darbinieki · atlase un avoti" order={50}>
        <p>
          VZD adreses punkts atrodas izvēlētā{" "}
          {kind === "buildings" ? "ēkas kontūrā" : "zemes gabala robežās"}.
          Iekļautas ar adresi saistītās telpu grupas; uzņēmumi atlasīti pēc
          precīza UR adreses koda. Adreses punkts nav juridisks ēkas vai īpašuma
          sastāva apliecinājums. Kopīga adrese neapliecina darbības vietu vai
          īpašumtiesības.
        </p>
        <p>
          Darbinieki: viena gada aktīvo uzņēmumu individuālo pārskatu summa.
          Uzņēmumi skaitīti vienreiz; trūkstoši pārskati netiek aizstāti ar
          nulli. Persona var strādāt vairākos uzņēmumos.
        </p>
        <p>
          <a
            href="https://data.gov.lv/dati/dataset/varis-atvertie-dati"
            target="_blank"
            rel="noreferrer"
          >
            VZD adrešu kopija
          </a>{" "}
          · {data.source.addressesImportedAt.slice(0, 10)}
          <br />
          <a
            href="https://data.gov.lv/dati/dataset/uznemumu-registrs"
            target="_blank"
            rel="noreferrer"
          >
            Uzņēmumu reģistrs
          </a>{" "}
          · {data.source.companiesObservedAt?.slice(0, 10)}
        </p>
      </MapInfoItem>
    </section>
  );
}
