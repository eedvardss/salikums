"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { ArrowUpRight, MapPin } from "lucide-react";
import { date, number } from "@/lib/format";
import ScrollResults from "./scroll-results";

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
  const [sources, setSources] = useState(false);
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
  return (
    <section
      className="address-context"
      aria-labelledby="address-title"
      aria-busy={busy}
    >
      <div className="section-title">
        <div>
          <h2 id="address-title">Juridiskā adrese</h2>
          {data && (
            <p className="address-caption">
              {data.address?.label || data.company.address}
            </p>
          )}
        </div>
        {map && (
          <Link className="button small" href={map}>
            <MapPin size={14} /> Vietas analīze kartē <ArrowUpRight size={13} />
          </Link>
        )}
      </div>
      {busy && !data && (
        <p role="status" className="empty-inline">
          Ielādējam adreses datus…
        </p>
      )}
      {error && (!data || !data.company.address_code) && (
        <p role="alert" className="empty-inline">
          {error}{" "}
          <button
            className="text-action"
            onClick={() => setAttempt((n) => n + 1)}
          >
            Mēģināt vēlreiz
          </button>
        </p>
      )}
      {data && (
        <>
          <p className="address-caption">
            {data.status === "resolved"
              ? "Adrese sasaistīta ar VZD datu kopiju pēc oficiālā UR adreses koda."
              : data.company.address_code
                ? "VZD adreses punktu pašlaik nevaram apstiprināt. Uzņēmumu saraksts izmanto UR adreses kodu."
                : "Šajā UR datu kopijā nav derīga adreses koda. Adreses punktu un citus uzņēmumus nevaram droši pārbaudīt."}
            {point?.precision === "parent_building_address" &&
              " Kartē norādīta ēka; uzņēmums reģistrēts telpu grupā."}
          </p>
          {data.company.address_code && (
            <>
              <div className="address-companies-heading">
                <h3>Šajā pašā adresē reģistrēti uzņēmumi</h3>
                <span>
                  {number(data.registered_companies.total)} citi uzņēmumi
                </span>
              </div>
              <p className="address-caption">
                UR vietējā datu kopija. Vienāda reģistrācijas adrese neapliecina
                īpašumtiesības vai savstarpēju saistību.
              </p>
              <ScrollResults
                label="Šajā adresē reģistrētie uzņēmumi"
                hasMore={
                  nextOffset.current < data.registered_companies.total &&
                  nextOffset.current < 100000
                }
                loading={busy}
                error={error}
                onLoadMore={() => {
                  if (
                    busy ||
                    nextOffset.current >= 100000 ||
                    nextOffset.current >= data.registered_companies.total
                  )
                    return;
                  setBusy(true);
                  if (error) setAttempt((n) => n + 1);
                  else setOffset(nextOffset.current);
                }}
                resetKey={company}
              >
                {data.registered_companies.items.length ? (
                  <ul className="address-companies">
                    {data.registered_companies.items.map((item) => (
                      <li key={item.registration_number}>
                        <Link
                          className="address-company-name"
                          href={`/company/${item.registration_number}`}
                        >
                          {item.name}
                        </Link>
                        <span className="address-company-meta">
                          {item.registration_number} ·{" "}
                          {item.status === "active" ? "Aktīvs" : "Neaktīvs"}
                        </span>
                        <Link
                          className="text-action address-compare"
                          href={`/compare?left=${company}&right=${item.registration_number}`}
                        >
                          Salīdzināt
                        </Link>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="empty-inline">
                    Šajā datu kopijā citu uzņēmumu ar tādu pašu adreses kodu
                    nav.
                  </p>
                )}
              </ScrollResults>
              {nextOffset.current >= 100000 &&
                nextOffset.current < data.registered_companies.total && (
                  <p className="source-note">
                    Pārējos uzņēmumus atrodi{" "}
                    <Link href="/companies">uzņēmumu meklēšanā</Link>.
                  </p>
                )}
            </>
          )}
          <div className="address-provenance">
            <button
              className="text-action source-toggle"
              aria-expanded={sources}
              aria-controls="address-sources"
              onClick={() => setSources(!sources)}
            >
              Adreses dati un avoti
            </button>
            {sources && (
              <div id="address-sources">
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
                  </a>{" "}
                  {data.source.observed_at && (
                    <>
                      ·{" "}
                      {data.source.storage === "local_snapshot"
                        ? "Vietējā kopija iegūta"
                        : "Iegūts"}{" "}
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
              </div>
            )}
          </div>
        </>
      )}
    </section>
  );
}
