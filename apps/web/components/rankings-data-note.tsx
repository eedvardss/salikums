import { ChevronDown } from "lucide-react";
import { date } from "@shared/lib/format";
import RankingsDataText from "@shared/components/rankings/rankings-data-text";
import type { RankingResult } from "@shared/lib/rankings";
import type { RankingOptions } from "@shared/components/rankings/use-company-rankings";

/** "Par datiem" under the ranking. */
export default function RankingsDataNote({
  options,
  municipalityCodeSource,
}: {
  options: RankingOptions | null;
  /** Where the shown ranking read its municipality codes. */
  municipalityCodeSource?: RankingResult["basis"]["municipality_code_source"];
}) {
  return (
    <details className="browse-method company-data-note">
      <summary>
        Par datiem <ChevronDown size={12} aria-hidden="true" />
      </summary>
      <RankingsDataText
        options={options}
        municipalityCodeSource={municipalityCodeSource}
      />
      <p>
        Vietējā uzņēmumu datu kopija: {date(options?.snapshot_at)}.{" "}
        <a
          href="https://data.gov.lv/dati/dataset/gada-parskati"
          target="_blank"
          rel="noreferrer"
        >
          UR gada pārskati ↗
        </a>{" "}
        ·{" "}
        <a
          href="https://data.gov.lv/dati/dataset/komersantu-ieprieksejos-tris-taksacijas-gados-samaksato-vid-administreto-nodoklu-kopsummas"
          target="_blank"
          rel="noreferrer"
        >
          VID gada nodokļu dati (NACE, ATVK) ↗
        </a>
      </p>
    </details>
  );
}
