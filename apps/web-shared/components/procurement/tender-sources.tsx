import { date } from "../../lib/format";
import type { TenderResults } from "../../lib/procurement";

/** Where the open tenders come from; bid openings have their own place. */
export default function TenderSources({
  data,
}: {
  data: TenderResults | null;
}) {
  if (!data?.sources.length) return null;
  return (
    <ul>
      {data.sources
        .filter((source) => source.key !== "eis_openings")
        .map((source) => (
          <li key={source.key}>
            <a href={source.dataset_url} target="_blank" rel="noreferrer">
              {source.title}
            </a>{" "}
            · {source.publisher} · {source.licence} · kopija{" "}
            {date(source.acquired_at)}
          </li>
        ))}
    </ul>
  );
}
