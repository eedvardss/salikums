"use client";
import { Briefcase } from "lucide-react";
import { MapInfoItem } from "./map-info";
import Link from "next/link";
import { useEffect, useState } from "react";
import type { PropertyFeature } from "@/lib/map-property-context";
import styles from "./map-property-values.module.css";
import {
  Disclosure,
  PropertySection,
  Rows,
  SourceLine,
  ui,
} from "./map-property-ui";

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
  useEffect(() => {
    setOffset(0);
  }, [key]);
  useEffect(() => {
    const controller = new AbortController();
    let active = true;
    const timeout = window.setTimeout(() => controller.abort(), 15000);
    setState((prev) => (prev.key === key ? { key, data: prev.data } : { key }));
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
      <p className={ui.status}>
        Uzņēmumu dati nav pieejami.{" "}
        <button
          type="button"
          className={ui.more}
          onClick={() => setAttempt((n) => n + 1)}
        >
          Mēģināt vēlreiz
        </button>
      </p>
    );
  if (!data)
    return (
      <p className={ui.status} role="status">
        Ielādē reģistrētos uzņēmumus…
      </p>
    );
  // Nothing registered at the object's addresses is not worth a section.
  if (!data.total) return null;
  const employees = data.employees;
  const preview = offset === 0 ? data.items.slice(0, 3) : [];
  const rest = offset === 0 ? data.items.slice(3) : data.items;
  const company = (item: Company, withAddress: boolean) => (
    <li key={item.registration_number}>
      <Link href={`/company/${item.registration_number}`}>
        <strong>{item.name}</strong>
        <small>
          {item.status === "active" ? "Aktīvs" : "Neaktīvs"} ·{" "}
          {item.registration_number}
        </small>
      </Link>
      {withAddress && <small>{item.address}</small>}
    </li>
  );
  return (
    <PropertySection
      icon={Briefcase}
      title={
        kind === "buildings"
          ? "Uzņēmumi ēkas adresēs"
          : "Uzņēmumi zemes adresēs"
      }
      label="Objektā reģistrētie uzņēmumi"
      aside={number.format(data.total)}
    >
      {employees.total != null && (
        <Rows
          rows={[
            {
              label: (
                <>
                  Darbinieki uzņēmumos
                  <small>
                    {employees.year} · {employees.covered}/{employees.eligible}{" "}
                    aktīvo uzņēmumu pārskati
                  </small>
                </>
              ),
              value: number.format(employees.total),
            },
          ]}
        />
      )}
      {preview.length > 0 && (
        <ul className={styles.companyList}>
          {preview.map((item) => company(item, false))}
        </ul>
      )}
      {(rest.length > 0 || offset > 0) && (
        <Disclosure
          lead={false}
          quiet
          title={`Skatīt uzņēmumus · ${data.total}`}
          open={offset > 0}
        >
          <ul className={styles.companyList}>
            {rest.map((item) => company(item, true))}
          </ul>
          {(offset > 0 || data.nextOffset !== null) && (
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
        </Disclosure>
      )}
      <MapInfoItem
        title="Uzņēmumi un darbinieki · atlase un avoti"
        order={24}
        anchor="companies"
      >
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
        <SourceLine
          name="VZD adrešu kopija"
          url="https://data.gov.lv/dati/dataset/varis-atvertie-dati"
          licence="CC BY 4.0"
          dataDate={data.source.addressesImportedAt.slice(0, 10)}
        />
        <SourceLine
          name="Uzņēmumu reģistrs"
          url="https://data.gov.lv/dati/dataset/uznemumu-registrs"
          licence="CC0"
          dataDate={data.source.companiesObservedAt?.slice(0, 10)}
        />
      </MapInfoItem>
    </PropertySection>
  );
}
