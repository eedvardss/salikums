"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import { date, number, plural, statusLabel } from "@shared/lib/format";
import {
  AboutData,
  Block,
  Chip,
  Empty,
  Status,
  TabTitle,
  tab,
} from "@design/company-tab-ui";
import ScrollResults from "./scroll-results";
import {
  useAddressContext,
  type AddressContext,
} from "@shared/components/company-address/use-address-context";
import styles from "./company-address.module.css";

// The map library loads only on the client, once the address has a point.
const CompanyLocationMap = dynamic(
  () => import("@design/company-location-map"),
  {
    ssr: false,
  },
);

/** The registered address on the map, and the other companies registered there. */
export default function CompanyAddress({ company }: { company: string }) {
  const context = useAddressContext(company);
  const { data, busy, error } = context;
  return (
    <section
      className="address-context"
      aria-labelledby="address-title"
      aria-busy={busy}
    >
      <TabTitle id="address-title">Adrese</TabTitle>
      {busy && !data && <Status loading="Ielādējam adreses datus…" />}
      {error && (!data || !data.company.address_code) && (
        <Status error={error} onRetry={context.retry} />
      )}
      {data && (
        <>
          <AddressSummary company={company} data={data} />
          {data.company.address_code ? (
            data.registered_companies.total > 0 ? (
              <Neighbours
                company={company}
                context={context}
                neighbours={data.registered_companies}
              />
            ) : (
              <Empty>Citu uzņēmumu šajā adresē nav.</Empty>
            )
          ) : (
            <Empty>
              Nav derīga adreses koda; citus uzņēmumus nevaram atrast.
            </Empty>
          )}
          <AddressSources data={data} />
        </>
      )}
    </section>
  );
}

function AddressSummary({
  company,
  data,
}: {
  company: string;
  data: AddressContext;
}) {
  const { map_point: point, registered_companies: neighbours } = data;
  const label = data.address?.label || data.company.address;
  const summary = (
    <>
      <p className={styles.address}>{label}</p>
      {neighbours.total > 0 && (
        <p className={styles.counts}>
          {number(neighbours.total)}{" "}
          {plural(neighbours.total, "cits uzņēmums", "citi uzņēmumi")} šajā
          adresē
          {neighbours.active != null &&
            ` · ${number(neighbours.active)} ${plural(neighbours.active, "aktīvs", "aktīvi")}`}
        </p>
      )}
    </>
  );
  // With a map point the address rides on the map; otherwise it stands alone.
  return point ? (
    <CompanyLocationMap company={company} point={point} label={label}>
      {summary}
    </CompanyLocationMap>
  ) : (
    <div className={styles.plain}>{summary}</div>
  );
}

/** The other companies at the address; the next page loads near the end of the list. */
function Neighbours({
  company,
  context,
  neighbours,
}: {
  company: string;
  context: ReturnType<typeof useAddressContext>;
  neighbours: AddressContext["registered_companies"];
}) {
  const { busy, error, left } = context;
  return (
    <Block title="Reģistrēti šajā adresē">
      <ScrollResults
        label="Uzņēmumi šajā adresē"
        hasMore={left > 0}
        loading={busy}
        error={neighbours.items.length ? error : ""}
        onLoadMore={context.loadMore}
      >
        <ul className={tab.list} aria-label="Uzņēmumi šajā adresē">
          {neighbours.items.map((item) => (
            <NeighbourRow
              key={item.registration_number}
              item={item}
              company={company}
            />
          ))}
        </ul>
      </ScrollResults>
      {left <= 0 && context.incomplete && (
        <p className={tab.empty}>
          Pārējos atrodi <Link href="/companies">uzņēmumu meklēšanā</Link>.
        </p>
      )}
    </Block>
  );
}

function NeighbourRow({
  item,
  company,
}: {
  item: AddressContext["registered_companies"]["items"][number];
  /** The company whose page this is. */
  company: string;
}) {
  return (
    <li className={tab.row}>
      <div className={tab.main}>
        <p className={tab.title}>
          <Link href={`/company/${item.registration_number}`}>{item.name}</Link>
        </p>
        <p className={tab.sub}>{item.registration_number}</p>
      </div>
      <div className={styles.end}>
        <Chip tone={item.status === "active" ? "ok" : "quiet"}>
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
  );
}

function AddressSources({ data }: { data: AddressContext }) {
  return (
    <AboutData>
      <p>
        {data.status === "resolved"
          ? "Adrese sasaistīta ar VZD datu kopiju pēc oficiālā UR adreses koda."
          : data.company.address_code
            ? "VZD adreses punktu pašlaik nevaram apstiprināt. Uzņēmumu saraksts izmanto UR adreses kodu."
            : "Šajā UR datu kopijā nav derīga adreses koda. Adreses punktu un citus uzņēmumus nevaram droši pārbaudīt."}
        {data.map_point?.precision === "parent_building_address" &&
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
        <a href={data.source.licence_url} target="_blank" rel="noreferrer">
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
          VZD avota faili atjaunināti {date(data.source.source_modified_at)}
        </p>
      )}
      {data.address?.updated_at && (
        <p>Adreses ieraksts atjaunināts {date(data.address.updated_at)}</p>
      )}
      <p>
        Uzņēmumu reģistrācijas adreses: UR vietējā datu kopija.{" "}
        <Link href="/sources">Datu aktualitāte</Link>
      </p>
    </AboutData>
  );
}
