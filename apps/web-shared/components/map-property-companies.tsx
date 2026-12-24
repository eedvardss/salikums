"use client";
import { Briefcase } from "lucide-react";
import { MapInfoItem } from "./map-info";
import Link from "next/link";
import { useEffect, useState } from "react";
import type { PropertyFeature } from "@shared/lib/map-property-context";
import styles from "@design/map-property-values.module.css";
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
type PropertyCompanies = {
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
const PAGE_SIZE = 30;
const PREVIEW_SIZE = 3;
const number = new Intl.NumberFormat("lv-LV", { maximumFractionDigits: 1 });

/** One page of the companies registered at the object's addresses. */
function usePropertyCompanies(kind: string, reference: string) {
  const key = `${kind}/${reference}`;
  const [state, setState] = useState<{
    key: string;
    data?: PropertyCompanies;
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
        const data: PropertyCompanies = await response.json();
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
  const current = state.key === key ? state : undefined;
  return {
    data: current?.data,
    failed: !!current?.error,
    retry: () => setAttempt((previous) => previous + 1),
    offset,
    setOffset,
  };
}

function CompanyList({
  companies,
  withAddress = false,
}: {
  companies: Company[];
  withAddress?: boolean;
}) {
  return (
    <ul className={styles.companyList}>
      {companies.map((company) => (
        <li key={company.registration_number}>
          <Link href={`/company/${company.registration_number}`}>
            <strong>{company.name}</strong>
            <small>
              {company.status === "active" ? "Aktīvs" : "Neaktīvs"} ·{" "}
              {company.registration_number}
            </small>
          </Link>
          {withAddress && <small>{company.address}</small>}
        </li>
      ))}
    </ul>
  );
}

function EmployeeTotal({
  total,
  year,
  covered,
  eligible,
}: PropertyCompanies["employees"]) {
  if (total == null) return null;
  return (
    <Rows
      rows={[
        {
          label: (
            <>
              Darbinieki uzņēmumos
              <small>
                {year} · {covered}/{eligible} aktīvo uzņēmumu pārskati
              </small>
            </>
          ),
          value: number.format(total),
        },
      ]}
    />
  );
}

function CompanyPages({
  data,
  offset,
  onOffsetChange,
}: {
  data: PropertyCompanies;
  offset: number;
  onOffsetChange: (offset: number) => void;
}) {
  const { nextOffset, items, total } = data;
  return (
    <nav aria-label="Uzņēmumu lapas" className={styles.pagination}>
      <button
        disabled={!offset}
        onClick={() => onOffsetChange(Math.max(0, offset - PAGE_SIZE))}
      >
        Iepriekšējie
      </button>
      <span>
        {offset + 1}–{offset + items.length} / {total}
      </span>
      <button
        disabled={nextOffset === null}
        onClick={() => onOffsetChange(nextOffset!)}
      >
        Nākamie
      </button>
    </nav>
  );
}

function CompanySources({
  kind,
  source,
}: {
  kind: string;
  source: PropertyCompanies["source"];
}) {
  return (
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
        Uzņēmumi skaitīti vienreiz; trūkstoši pārskati netiek aizstāti ar nulli.
        Persona var strādāt vairākos uzņēmumos.
      </p>
      <SourceLine
        name="VZD adrešu kopija"
        url="https://data.gov.lv/dati/dataset/varis-atvertie-dati"
        licence="CC BY 4.0"
        dataDate={source.addressesImportedAt.slice(0, 10)}
      />
      <SourceLine
        name="Uzņēmumu reģistrs"
        url="https://data.gov.lv/dati/dataset/uz"
        licence="CC0"
        dataDate={source.companiesObservedAt?.slice(0, 10)}
      />
    </MapInfoItem>
  );
}

/** Companies registered at the addresses of the selected parcel or building. */
export default function MapPropertyCompanies({
  feature,
}: {
  feature: PropertyFeature;
}) {
  const { kind, reference } = feature.properties;
  const { data, failed, retry, offset, setOffset } = usePropertyCompanies(
    kind,
    reference,
  );
  if (failed)
    return (
      <p className={ui.status}>
        Uzņēmumu dati nav pieejami.{" "}
        <button type="button" className={ui.more} onClick={retry}>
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
  // The first page previews a few companies above the full, addressed list.
  const previewed = offset === 0 ? PREVIEW_SIZE : 0;
  const preview = data.items.slice(0, previewed);
  const rest = data.items.slice(previewed);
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
      <EmployeeTotal {...data.employees} />
      {preview.length > 0 && <CompanyList companies={preview} />}
      {(rest.length > 0 || offset > 0) && (
        <Disclosure
          lead={false}
          quiet
          title={`Skatīt uzņēmumus · ${data.total}`}
          open={offset > 0}
        >
          <CompanyList companies={rest} withAddress />
          {(offset > 0 || data.nextOffset !== null) && (
            <CompanyPages
              data={data}
              offset={offset}
              onOffsetChange={setOffset}
            />
          )}
        </Disclosure>
      )}
      <CompanySources kind={kind} source={data.source} />
    </PropertySection>
  );
}
