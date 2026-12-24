"use client";
import { MapInfoItem } from "@shared/components/map-info";

import { useEffect, useState } from "react";
import { ArrowUpRight, Droplets, Flame } from "lucide-react";
import {
  Disclosure,
  PropertySection,
  Rows,
} from "@shared/components/map-property-ui";
import {
  historicalArrearsLines,
  WATER_ARREARS_CAVEAT,
  type HistoricalLine,
  type HistoricalWaterArrears,
} from "@shared/lib/map-water-arrears";

type Tariff = {
  stale?: boolean;
  id: string;
  provider: string;
  territory: string;
  tariff: number;
  vat: "excluded" | "unspecified";
  sourceUpdatedAt: string;
  sourceUrl: string;
  decisionUrl?: string | null;
};
type Debt = {
  stale?: boolean;
  provider: string;
  amount: number;
  asOf: string;
  address: string;
  sourceUrl: string;
  kind: "reported-debt" | "repayment-agreement";
  repaymentDelayed?: boolean;
};
type UtilityData = {
  tariffs: Tariff[];
  debts: Debt[];
  /** A dated historical report, kept apart from the live debts above. */
  historicalWaterArrears?: HistoricalWaterArrears | null;
};
const money = new Intl.NumberFormat("lv-LV", {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});
const STALE = "Pēdējie pārbaudītie dati — avots pašlaik nav sasniedzams.";

function dateLabel(value: string) {
  return new Intl.DateTimeFormat("lv-LV").format(
    new Date(value.slice(0, 10) + "T12:00:00Z"),
  );
}

/** One line of the historical Rīgas ūdens report: an amount, or why there is none. */
function HistoricalArrears({
  line,
  history,
}: {
  line: HistoricalLine;
  history: HistoricalWaterArrears;
}) {
  const record = line.record;
  return (
    <Disclosure icon={Droplets} title={line.headline} hint={line.caption}>
      {history.fixture && (
        <p>
          <strong>TESTA DATI</strong> — sintētiski izstrādes dati, nevis Rīgas
          ūdens pārskats.
        </p>
      )}
      {record && (
        <Rows
          rows={[
            { label: "Adrese", value: record.address },
            ...(record.reportAddress !== record.address
              ? [{ label: "Adrese pārskatā", value: record.reportAddress }]
              : []),
          ]}
        />
      )}
      {record?.kind === "repayment-agreement" && (
        <p>
          Atlikums saskaņā ar noslēgto maksājumu grafiku.
          {record.repaymentDelayed
            ? " Pārskatā atzīmēts maksājumu kavējums."
            : ""}
        </p>
      )}
      {!record && line.id === "not-listed" && (
        <p>
          Ēka šajā pārskatā nav minēta. Tas nenozīmē, ka parāda nav — tas nav
          zināms.
        </p>
      )}
      {!record && line.id === "not-attributable" && (
        <p>
          Pārskata adresi nevar viennozīmīgi piesaistīt vienai ēkai, tāpēc summa
          netiek rādīta.
        </p>
      )}
      <MapInfoItem title="Ūdens parādi · vēsturisks pārskats" order={76}>
        <p>{WATER_ARREARS_CAVEAT}</p>
        <a
          href={record?.sourceUrl ?? history.sourceUrl}
          target="_blank"
          rel="noreferrer"
        >
          SIA “Rīgas ūdens” · publicētais pārskats
          <ArrowUpRight size={13} aria-hidden="true" />
        </a>
      </MapInfoItem>
    </Disclosure>
  );
}

/** Source facts only; missing coverage must never imply a zero bill or debt. */
export default function PlaceUtilities({
  address,
}: {
  address?: string | null;
}) {
  const [loaded, setLoaded] = useState<{
    address: string;
    data: UtilityData;
  } | null>(null);
  useEffect(() => {
    if (!address || address.length < 3) return;
    const controller = new AbortController();
    const timer = window.setTimeout(() => controller.abort(), 30_000);
    fetch(`/api/v1/map/utilities?${new URLSearchParams({ address })}`, {
      signal: controller.signal,
      cache: "no-store",
    })
      .then(async (response) => {
        if (!response.ok) return;
        const data = (await response.json()) as UtilityData;
        if (
          !controller.signal.aborted &&
          Array.isArray(data.tariffs) &&
          Array.isArray(data.debts)
        ) {
          setLoaded({ address, data });
        }
      })
      .catch(() => {})
      .finally(() => window.clearTimeout(timer));
    return () => {
      controller.abort();
      window.clearTimeout(timer);
    };
  }, [address]);
  const data = loaded && loaded.address === address ? loaded.data : null;
  const history = data?.historicalWaterArrears ?? null;
  const historyLines = historicalArrearsLines(history);
  if (
    !data ||
    (!data.tariffs.length && !data.debts.length && !historyLines.length)
  )
    return null;

  return (
    <PropertySection title="Komunālie pakalpojumi" icon={Flame}>
      {data.tariffs.map((tariff) => (
        <Disclosure
          key={tariff.id}
          icon={Flame}
          title={`${money.format(tariff.tariff)} €/MWh`}
          hint={`Teritorijas siltuma tarifs · ${tariff.territory}`}
        >
          {tariff.stale && <p>{STALE}</p>}
          <Rows
            rows={[
              { label: "Piegādātājs", value: tariff.provider },
              {
                label: "PVN",
                value:
                  tariff.vat === "excluded"
                    ? "Nav iekļauts"
                    : "Avotā nav precizēts",
              },
              {
                label: "Avota atjauninājums",
                value: dateLabel(tariff.sourceUpdatedAt),
              },
            ]}
          />
          <MapInfoItem
            title={`Siltuma tarifs · ${tariff.territory}`}
            order={70}
          >
            <p>
              Teritorijas tarifs. Šīs ēkas pieslēgums centralizētajai apkurei
              nav apstiprināts; rēķins atkarīgs no patēriņa.
            </p>
            <a
              href={tariff.decisionUrl || tariff.sourceUrl}
              target="_blank"
              rel="noreferrer"
            >
              SPRK · {tariff.decisionUrl ? "tarifa lēmums" : "tarifu karte"}
              <ArrowUpRight size={13} aria-hidden="true" />
            </a>
          </MapInfoItem>
        </Disclosure>
      ))}
      {data.debts.map((debt) => (
        <Disclosure
          key={`${debt.provider}-${debt.sourceUrl}`}
          icon={debt.provider === "Rīgas ūdens" ? Droplets : Flame}
          title={`${money.format(debt.amount)} €`}
          hint={`${debt.provider} · ${
            debt.kind === "repayment-agreement"
              ? "vienošanās atlikums"
              : "ēkas parāds"
          } uz ${dateLabel(debt.asOf)}`}
        >
          {debt.stale && <p>{STALE}</p>}
          <Rows rows={[{ label: "Adrese avotā", value: debt.address }]} />
          {debt.kind === "repayment-agreement" && (
            <p>
              Atlikums saskaņā ar noslēgto maksājumu grafiku.
              {debt.repaymentDelayed
                ? " Avotā atzīmēts maksājumu kavējums."
                : ""}
            </p>
          )}
          <MapInfoItem title={`Ēkas parāds · ${debt.provider}`} order={75}>
            <p>
              Visas ēkas kopējais parāds publicētajā datumā. Tas nav konkrēta
              dzīvokļa, iedzīvotāja vai šajā adresē reģistrēta uzņēmuma parāds.
            </p>
            {debt.provider === "Rīgas Siltums" && (
              <p>Kārtējā mēneša rēķins nav iekļauts.</p>
            )}
            <a href={debt.sourceUrl} target="_blank" rel="noreferrer">
              {debt.provider} · publicētais pārskats
              <ArrowUpRight size={13} aria-hidden="true" />
            </a>
          </MapInfoItem>
        </Disclosure>
      ))}
      {history &&
        historyLines.map((line) => (
          <HistoricalArrears key={line.id} line={line} history={history} />
        ))}
    </PropertySection>
  );
}
