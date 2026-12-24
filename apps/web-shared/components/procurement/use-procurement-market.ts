import { useRouter, useSearchParams } from "next/navigation";
import { useFetched } from "@design/company-tab-ui";
import type {
  MarketOptions,
  ProcurementMarketData,
} from "../../lib/procurement-market";

/** Construction, shown until another area is chosen. */
const defaultCpv = "45";

export const areaHref = (cpv: string) => `/procurement/market?cpv=${cpv}`;

/** /procurement/market: the CPV area in the URL, its figures and the areas around it. */
export function useProcurementMarket() {
  const asked = useSearchParams().get("cpv");
  const router = useRouter();
  const cpv = asked && /^[0-9]{2,5}$/.test(asked) ? asked : defaultCpv;
  const division = cpv.slice(0, 2);
  const openArea = (code: string) =>
    router.push(areaHref(code), { scroll: false });
  const options = useFetched<MarketOptions>(
    "/api/v1/procurement/market/options",
    "Jomu sarakstu neizdevās ielādēt.",
  );
  const { data, error, retry } = useFetched<ProcurementMarketData>(
    `/api/v1/procurement/market?cpv=${cpv}`,
    "Tirgus pārskatu neizdevās ielādēt.",
  );
  return {
    division,
    openArea,
    divisionChoice: {
      title: "CPV joma",
      value: division,
      onChange: openArea,
      // Largest areas first.
      options: [...(options.data?.divisions || [])]
        .sort((a, b) => b.parts - a.parts)
        .map(({ code, label, parts }) => ({
          value: code,
          label: label || `CPV ${code}`,
          title: `CPV ${code}${label ? ` · ${label}` : ""}`,
          count: parts,
        })),
    },
    /** The CPV levels above this one: 45233 → 45, 452, 4523. */
    widerAreas: [2, 3, 4, 5]
      .filter((length) => length < cpv.length)
      .map((length) => cpv.slice(0, length)),
    /** The chosen area's figures; null while another area's are still shown. */
    market: data && data.cpv === cpv ? data : null,
    error,
    retry,
  };
}
