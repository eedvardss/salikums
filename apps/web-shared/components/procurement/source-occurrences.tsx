import Link from "next/link";
import type { ContractEvent } from "../../lib/procurement";

/** The source records one contract document was read from, one per party. */
export default function SourceOccurrences({
  occurrences,
  className,
}: {
  occurrences: ContractEvent["source_occurrences"];
  className: string;
}) {
  return (
    <ul className={className}>
      {occurrences.map((occurrence) => (
        <li key={occurrence.id}>
          <Link href={`/company/${occurrence.company.registration_number}`}>
            {occurrence.company.name}
          </Link>
          <span>
            {occurrence.role === "buyer" ? "Pasūtītājs" : "Piegādātājs"} ·{" "}
            {occurrence.source_id}
          </span>
          {occurrence.source_file && <span>{occurrence.source_file}</span>}
        </li>
      ))}
    </ul>
  );
}
