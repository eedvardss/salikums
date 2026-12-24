import { number, plural } from "../../lib/format";
import {
  familyTitles,
  type CompanyRecords,
  type FactFamily,
} from "../../lib/register-facts";
import { useFetched } from "../use-fetched";

const order: FactFamily[] = [
  "min_wage",
  "blacklist",
  "decisions",
  "commitments",
  "complaints",
  "public_benefit",
  "interest_representatives",
];

/** Official decisions, lists, complaints and statuses, grouped by their list. */
export function useCompanyRecords(company: string) {
  const { data, error, retry } = useFetched<CompanyRecords>(
    `/api/v1/companies/${company}/records`,
    "Lēmumu un statusu datus neizdevās ielādēt.",
  );
  const items = data?.items ?? [];
  const sources = new Map(data?.sources.map((source) => [source.key, source]));
  const groups = order.flatMap((family) => {
    const records = items.filter((item) => item.family === family);
    return records.length
      ? {
          family,
          title: familyTitles[family],
          items: records,
          source: sources.get(records[0].source),
        }
      : [];
  });
  return {
    data,
    error,
    retry,
    loading: !data && !error,
    groups,
    total: `${number(items.length)} ${plural(items.length, "ieraksts", "ieraksti")}`,
  };
}
