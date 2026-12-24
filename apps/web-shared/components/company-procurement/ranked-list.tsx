import type { ReactNode } from "react";
import { More, tab } from "../company-tab-ui";
import { useReveal } from "../use-reveal";

/** A dense name / figure list, five rows first and ten more per step. */
export function Ranked({
  rows,
}: {
  rows: { key: string; name: ReactNode; figure: string }[];
}) {
  const { count, more } = useReveal(5, 10);
  return (
    <>
      <ul className={tab.list} data-dense>
        {rows.slice(0, count).map((row) => (
          <li className={tab.row} key={row.key}>
            <div className={tab.main}>
              <p className={tab.name}>{row.name}</p>
            </div>
            <div className={tab.end}>
              <span className={tab.muted}>{row.figure}</span>
            </div>
          </li>
        ))}
      </ul>
      <More left={rows.length - count} onClick={more} />
    </>
  );
}
