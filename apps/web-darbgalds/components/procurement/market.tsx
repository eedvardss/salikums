"use client";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { number, plural } from "@shared/lib/format";
import type {
  MarketOptions,
  ProcurementMarketData,
} from "@shared/lib/procurement-market";
import { useFetched } from "@design/company-tab-ui";
import PaneHeader from "../workbench/pane-header";
import { PaneBody, PaneEmpty } from "../workbench/pane-parts";
import { RailChoice } from "../workbench/rail";
import { RecordList, RecordRow } from "../workbench/record-list";
import { ProcurementSections } from "../workbench/section-links";
import Workbench from "../workbench/workbench";
import { LargestParties, MarketSummary, MarketYears } from "./market-figures";

/** Construction, shown until another area is chosen. */
const defaultCpv = "45";
const cpvFromUrl = (value: string | null) =>
  value && /^[0-9]{2,5}$/.test(value) ? value : defaultCpv;
const areaHref = (cpv: string) => `/procurement/market?cpv=${cpv}`;

/** One CPV market from IUB result notices: value per year, competition, main suppliers and buyers. */
export default function ProcurementMarket() {
  const params = useSearchParams();
  const router = useRouter();
  const cpv = cpvFromUrl(params.get("cpv"));
  const division = cpv.slice(0, 2);
  const options = useFetched<MarketOptions>(
    "/api/v1/procurement/market/options",
    "Jomu sarakstu neizdevās ielādēt.",
  );
  const { data, error, retry } = useFetched<ProcurementMarketData>(
    `/api/v1/procurement/market?cpv=${cpv}`,
    "Tirgus pārskatu neizdevās ielādēt.",
  );
  const market = data && data.cpv === cpv ? data : null;
  const divisions = [...(options.data?.divisions || [])].sort(
    (a, b) => b.parts - a.parts,
  );
  return (
    <Workbench
      railLabel="Jomas"
      workLabel="Tirgus"
      sideLabel="Lielākie"
      side={market?.available && <LargestParties market={market} />}
      rail={
        <>
          <ProcurementSections current="market" />
          <RailChoice
            title="CPV joma"
            kind="view"
            limit={12}
            value={division}
            onChange={(code) => router.push(areaHref(code), { scroll: false })}
            options={divisions.map(({ code, label, parts }) => ({
              value: code,
              label: label || `CPV ${code}`,
              title: `CPV ${code}${label ? ` · ${label}` : ""}`,
              count: parts,
            }))}
          />
        </>
      }
    >
      <PaneHeader
        title={market ? market.label || `CPV ${market.cpv}` : "Tirgus pa jomām"}
        meta={
          market ? `CPV ${market.cpv}` : !error && "Ielādē tirgus pārskatu…"
        }
      >
        {widerAreas(cpv).map((code) => (
          <Link key={code} className="button" href={areaHref(code)}>
            CPV {code}
          </Link>
        ))}
        {market?.available && (
          <Link
            className="button"
            href={`/procurement/tenders?cpv=${division}`}
          >
            {number(market.open_tenders ?? 0)}{" "}
            {plural(
              market.open_tenders ?? 0,
              "atvērts konkurss",
              "atvērti konkursi",
            )}
          </Link>
        )}
      </PaneHeader>
      {error && (
        <PaneEmpty
          failed
          title="Tirgus pārskats nav pieejams"
          actions={
            <button type="button" className="button" onClick={retry}>
              Mēģināt vēlreiz
            </button>
          }
        >
          {error}
        </PaneEmpty>
      )}
      {market && !market.available && (
        <PaneEmpty title="Šajā jomā IUB rezultātu paziņojumu nav" />
      )}
      {market?.available && (
        <>
          <MarketSummary market={market} />
          <PaneHeader level={2} title="Līgumcena pa gadiem" />
          <PaneBody>
            <MarketYears years={market.years || []} />
          </PaneBody>
        </>
      )}
      {market && market.children.length > 0 && (
        <>
          <PaneHeader level={2} title="Šaurākas jomas" meta="līguma daļas" />
          <RecordList>
            {market.children.map((area) => (
              <RecordRow
                key={area.code}
                title={area.label || `CPV ${area.code}`}
                href={areaHref(area.code)}
                aside={number(area.parts)}
                rowProps={{ "data-row": true }}
              />
            ))}
          </RecordList>
        </>
      )}
      {market?.note && (
        <details className="data-note">
          <summary>Kā aprēķināts</summary>
          <p>{market.note}</p>
        </details>
      )}
    </Workbench>
  );
}

/** The CPV levels above this one: 45233 → 45, 452, 4523. */
const widerAreas = (cpv: string) =>
  [2, 3, 4, 5]
    .filter((length) => length < cpv.length)
    .map((length) => cpv.slice(0, length));
