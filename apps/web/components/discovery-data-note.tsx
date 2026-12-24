import { ChevronDown } from "lucide-react";
import { date } from "@shared/lib/format";
import DiscoveryDataText from "@shared/components/companies/discovery-data-text";
import type { DiscoveryOptions } from "@shared/components/companies/use-discovery-options";

/** "Par datiem" under the company list. */
export default function DiscoveryDataNote({
  options,
}: {
  options: DiscoveryOptions | null;
}) {
  return (
    <details className="browse-method company-data-note">
      <summary>
        Par datiem <ChevronDown size={12} aria-hidden="true" />
      </summary>
      <DiscoveryDataText options={options} />
      <p>
        Vietējā uzņēmumu datu kopija: {date(options?.snapshot_at)}.{" "}
        <a
          href="https://data.gov.lv/dati/dataset/gada-parskati"
          target="_blank"
          rel="noreferrer"
        >
          UR gada pārskati ↗
        </a>
      </p>
    </details>
  );
}
