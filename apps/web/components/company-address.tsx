"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { ArrowUpRight, MapPin } from "lucide-react";
import { date, number, statusLabel } from "@/lib/format";
import {
  AboutData,
  Block,
  Chip,
  Empty,
  More,
  Stats,
  Status,
  TabTitle,
  tab,
} from "./company-tab-ui";
import styles from "./company-address.module.css";

type Neighbor = {
  registration_number: string;
  name: string;
  status: string;
  address: string;
};
type AddressContext = {
  status: "resolved" | "unresolved" | "unavailable";
  company: { address: string; address_code: string | null };
  address: { label: string; updated_at: string | null } | null;
  map_point: { latitude: number; longitude: number; precision: string } | null;
  registered_companies: {
    items: Neighbor[];
    total: number;
    limit: number;
    offset: number;
  };
  source: {
    publisher: string;
    url: string;
    licence: string;
    licence_url: string;
    observed_at: string | null;
    storage?: "local_snapshot";
    source_modified_at?: string;
  };
  notes: string[];
};

export default function CompanyAddress({ company }: { company: string }) {
  const [data, setData] = useState<AddressContext | null>(null);
  const [offset, setOffset] = useState(0);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const nextOffset = useRef(0);
  useEffect(() => {
    const abort = new AbortController();
    setBusy(true);
    setError("");
    fetch(`/api/v1/companies/${company}/address?offset=${offset}`, {
      signal: abort.signal,
    })
      .then(async (response) => {
        if (!response.ok)
          throw new Error("Adreses kontekstu neizdevās ielādēt.");
        return response.json() as Promise<AddressContext>;
      })
      .then((result) => {
        if (abort.signal.aborted) return;
        const page = result.registered_companies;
        if (page.items.length === 0 && page.total > offset) throw new Error();
        nextOffset.current = offset + page.items.length;
        setData((previous) => ({
          ...result,
          registered_companies: {
            ...result.registered_companies,
            items:
              offset && previous
                ? [
                    ...new Map(
                      [
                        ...previous.registered_companies.items,
                        ...result.registered_companies.items,
                      ].map((item) => [item.registration_number, item]),
                    ).values(),
                  ]
                : result.registered_companies.items,
          },
        }));
      })
      .catch(() => {
        if (!abort.signal.aborted)
          setError("Adreses kontekstu neizdevās ielādēt.");
      })
      .finally(() => {
        if (!abort.signal.aborted) setBusy(false);
      });
    return () => abort.abort();
  }, [company, offset, attempt]);

  const point = data?.map_point;
  const map = point ? `/map?company=${company}` : null;
  const neighbours = data?.registered_companies;
  const left = neighbours
    ? Math.min(neighbours.total, 100000) - neighbours.items.length
    : 0;
  return (
    <section
      className="address-context"
      aria-labelledby="address-title"
      aria-busy={busy}
    >
      <TabTitle
        id="address-title"
        actions={
          map && (
            <Link className="button small" href={map}>
              <MapPin size={14} /> Vietas analīze kartē{" "}
              <ArrowUpRight size={13} />
            </Link>
          )
        }
      >
        Adrese
      </TabTitle>
      {busy && !data && <Status loading="Ielādējam adreses datus…" />}
      {error && (!data || !data.company.address_code) && (
        <Status error={error} onRetry={() => setAttempt((n) => n + 1)} />
      )}
      {data && (
        <>
          <p className={styles.address}>
            {data.address?.label || data.company.address}
          </p>
          {data.company.address_code ? (
            neighbours && neighbours.total > 0 ? (
              <>
                <Stats
                  items={[
                    {
                      label: "Citi uzņēmumi šajā adresē",
                      value: number(neighbours.total),
                    },
                  ]}
                />
                <Block title="Reģistrēti šajā adresē">
                  <ul className={tab.list} aria-label="Uzņēmumi šajā adresē">
                    {neighbours.items.map((item) => (
                      <li className={tab.row} key={item.registration_number}>
                        <div className={tab.main}>
                          <p className={tab.title}>
                            <Link href={`/company/${item.registration_number}`}>
                              {item.name}
                            </Link>
                          </p>
                          <p className={tab.sub}>{item.registration_number}</p>
                        </div>
                        <div className={styles.end}>
                          <Chip
                            tone={item.status === "active" ? "ok" : "quiet"}
                          >
                            {statusLabel(item.status)}
                          </Chip>
                          <Link
                            className={styles.compare}
                            href={`/compare?left=${company}&right=${item.registration_number}`}
                            aria-label={`Salīdzināt ar ${item.name}`}
                          >
                            Salīdzināt
                          </Link>
                        </div>
                      </li>
                    ))}
                  </ul>
                  <More
                    left={left}
                    busy={busy}
                    onClick={() => {
                      if (busy) return;
                      setBusy(true);
                      if (error) setAttempt((n) => n + 1);
                      else setOffset(nextOffset.current);
                    }}
                  />
                  {error && (
                    <Status
                      error={error}
                      onRetry={() => setAttempt((n) => n + 1)}
                    />
                  )}
                  {left <= 0 && nextOffset.current < neighbours.total && (
                    <p className={tab.empty}>
                      Pārējos atrodi{" "}
                      <Link href="/companies">uzņēmumu meklēšanā</Link>.
                    </p>
                  )}
                </Block>
              </>
            ) : (
              <Empty>Citu uzņēmumu šajā adresē nav.</Empty>
            )
          ) : (
            <Empty>
              Nav derīga adreses koda; citus uzņēmumus nevaram atrast.
            </Empty>
          )}
          <AboutData>
            <p>
              {data.status === "resolved"
                ? "Adrese sasaistīta ar VZD datu kopiju pēc oficiālā UR adreses koda."
                : data.company.address_code
                  ? "VZD adreses punktu pašlaik nevaram apstiprināt. Uzņēmumu saraksts izmanto UR adreses kodu."
                  : "Šajā UR datu kopijā nav derīga adreses koda. Adreses punktu un citus uzņēmumus nevaram droši pārbaudīt."}
              {point?.precision === "parent_building_address" &&
                " Kartē norādīta ēka; uzņēmums reģistrēts telpu grupā."}
            </p>
            {data.company.address_code && (
              <p>
                UR vietējā datu kopija. Vienāda reģistrācijas adrese neapliecina
                īpašumtiesības vai savstarpēju saistību.
              </p>
            )}
            <p>
              <a href={data.source.url} target="_blank" rel="noreferrer">
                {data.source.publisher}
              </a>{" "}
              ·{" "}
              <a
                href={data.source.licence_url}
                target="_blank"
                rel="noreferrer"
              >
                {data.source.licence}
              </a>
              {data.source.observed_at && (
                <>
                  {" "}
                  ·{" "}
                  {data.source.storage === "local_snapshot"
                    ? "vietējā kopija iegūta"
                    : "iegūts"}{" "}
                  {date(data.source.observed_at)}
                </>
              )}
            </p>
            {data.source.source_modified_at && (
              <p>
                VZD avota faili atjaunināti{" "}
                {date(data.source.source_modified_at)}
              </p>
            )}
            {data.address?.updated_at && (
              <p>
                Adreses ieraksts atjaunināts {date(data.address.updated_at)}
              </p>
            )}
            <p>
              Uzņēmumu reģistrācijas adreses: UR vietējā datu kopija.{" "}
              <Link href="/sources">Datu aktualitāte</Link>
            </p>
          </AboutData>
        </>
      )}
    </section>
  );
}
