"use client";

import { useState, type CSSProperties } from "react";
import Link from "next/link";
import { splitCompanyTitle } from "@shared/lib/company-title";
import type { RecentCompany } from "@shared/lib/recent-companies";
import { RecentViewTime } from "@shared/components/recent-companies";
import SlidingHighlight from "./sliding-highlight";

const recentRowId = (index: number) => `recent-company-${index}`;
const RECENT_COLLAPSED = 5;

/**
 * Recently viewed companies in the results card while the field is empty:
 * the same rows, highlight and type as search results, so typing swaps the
 * card's content in place.
 */
export function RecentBody({
  items,
  onClear,
}: {
  items: RecentCompany[];
  onClear: () => void;
}) {
  const [expanded, setExpanded] = useState(false);
  const [hovered, setHovered] = useState(-1);
  const now = Date.now();
  const shown = expanded ? items : items.slice(0, RECENT_COLLAPSED);
  return (
    <section
      className="fl-results fl-recent"
      aria-labelledby="recent-companies-title"
    >
      <div className="fl-count fl-recent-head">
        <h2 id="recent-companies-title">Nesen skatītie uzņēmumi</h2>
        <button type="button" className="fl-link" onClick={onClear}>
          Notīrīt vēsturi
        </button>
      </div>
      <SlidingHighlight activeId={hovered >= 0 ? recentRowId(hovered) : null}>
        <ul onMouseLeave={() => setHovered(-1)}>
          {shown.map((item, index) => {
            const { name, form } = splitCompanyTitle(item.name);
            return (
              <li key={item.id}>
                <Link
                  id={recentRowId(index)}
                  href={`/company/${encodeURIComponent(item.id)}`}
                  className="fl-hit"
                  style={{ "--i": index } as CSSProperties}
                  onMouseMove={() => index !== hovered && setHovered(index)}
                  onFocus={() => setHovered(index)}
                  onBlur={() => setHovered(-1)}
                >
                  <span className="fl-name" title={item.name}>
                    {name}
                  </span>
                  <RecentViewTime item={item} now={now} className="fl-form" />
                  <span className="fl-meta">
                    {form ? `${form} · ` : ""}
                    {item.id}
                  </span>
                </Link>
              </li>
            );
          })}
        </ul>
      </SlidingHighlight>
      {items.length > RECENT_COLLAPSED && (
        <div className="fl-recent-foot">
          <button
            type="button"
            className="fl-link"
            aria-expanded={expanded}
            onClick={() => setExpanded(!expanded)}
          >
            {expanded ? "Rādīt mazāk" : `Rādīt visus (${items.length})`}
          </button>
        </div>
      )}
    </section>
  );
}
