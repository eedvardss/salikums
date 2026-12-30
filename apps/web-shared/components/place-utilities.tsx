"use client";
import { ArrowUpRight, Droplets, Flame } from "lucide-react";
import {
  UtilityFacts,
  UtilityRow,
  UtilitySection,
} from "@design/place-utility-rows";
import { MapInfoItem } from "./map-info";
import {
  usePlaceUtilities,
  type Debt,
  type Tariff,
} from "./use-place-utilities";
import {
  heatingNote,
  overdueNote,
  type HeatingNote,
} from "../lib/map-heating-arrears";
import {
  historicalArrearsLines,
  WATER_ARREARS_CAVEAT,
  type HistoricalLine,
  type HistoricalWaterArrears,
} from "../lib/map-water-arrears";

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
    <UtilityRow icon={Droplets} title={line.headline} hint={line.caption}>
      {history.fixture && (
        <p>
          <strong>TESTA DATI</strong> — sintētiski izstrādes dati, nevis Rīgas
          ūdens pārskats.
        </p>
      )}
      {record && (
        <UtilityFacts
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
    </UtilityRow>
  );
}

function TariffRow({ tariff }: { tariff: Tariff }) {
  return (
    <UtilityRow
      icon={Flame}
      title={`${money.format(tariff.tariff)} €/MWh`}
      hint={`Teritorijas siltuma tarifs · ${tariff.territory}`}
    >
      {tariff.stale && <p>{STALE}</p>}
      <UtilityFacts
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
      <MapInfoItem title={`Siltuma tarifs · ${tariff.territory}`} order={70}>
        <p>
          Teritorijas tarifs. Šīs ēkas pieslēgums centralizētajai apkurei nav
          apstiprināts; rēķins atkarīgs no patēriņa.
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
    </UtilityRow>
  );
}

/** The heating list has no amount for this building: say why, with the list's date. */
function HeatingNoteRow({ note }: { note: HeatingNote }) {
  return (
    <UtilityRow icon={Flame} title={note.headline} hint={note.caption}>
      {note.paragraphs.map((paragraph) => (
        <p key={paragraph}>{paragraph}</p>
      ))}
      {note.sourceUrl && (
        <a href={note.sourceUrl} target="_blank" rel="noreferrer">
          Rīgas Siltums · publicētais pārskats
          <ArrowUpRight size={13} aria-hidden="true" />
        </a>
      )}
    </UtilityRow>
  );
}

function DebtRow({ debt, overdue }: { debt: Debt; overdue: string }) {
  return (
    <UtilityRow
      icon={debt.provider === "Rīgas ūdens" ? Droplets : Flame}
      title={`${money.format(debt.amount)} €`}
      hint={`${debt.provider} · ${
        debt.kind === "repayment-agreement"
          ? "vienošanās atlikums"
          : "ēkas parāds"
      } uz ${dateLabel(debt.asOf)}`}
    >
      {overdue && <p>{overdue}</p>}
      <UtilityFacts rows={[{ label: "Adrese avotā", value: debt.address }]} />
      {debt.kind === "repayment-agreement" && (
        <p>
          Atlikums saskaņā ar noslēgto maksājumu grafiku.
          {debt.repaymentDelayed ? " Avotā atzīmēts maksājumu kavējums." : ""}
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
    </UtilityRow>
  );
}

/** Source facts only; missing coverage must never imply a zero bill or debt. */
export default function PlaceUtilities({
  address,
}: {
  address?: string | null;
}) {
  const data = usePlaceUtilities(address);
  const history = data?.historicalWaterArrears ?? null;
  const historyLines = historicalArrearsLines(history);
  const note = heatingNote(data?.heatingArrears);
  if (
    !data ||
    (!data.tariffs.length &&
      !data.debts.length &&
      !note &&
      !historyLines.length)
  )
    return null;

  return (
    <UtilitySection title="Komunālie pakalpojumi">
      {data.tariffs.map((tariff) => (
        <TariffRow key={tariff.id} tariff={tariff} />
      ))}
      {data.debts.map((debt) => (
        <DebtRow
          key={`${debt.provider}-${debt.sourceUrl}`}
          debt={debt}
          overdue={overdueNote(data.heatingArrears)}
        />
      ))}
      {note && <HeatingNoteRow note={note} />}
      {history &&
        historyLines.map((line) => (
          <HistoricalArrears key={line.id} line={line} history={history} />
        ))}
    </UtilitySection>
  );
}
