"use client";

import { number, plural } from "../../lib/format";
import { dayHeading, dayParts, dayRange, daysBetween } from "../../lib/days";
import styles from "@design/deadline-chart.module.css";

const SPAN = 35;

/**
 * Open tenders per deadline day for the next five weeks. Weekdays get a column
 * each; an empty weekend folds into a narrow gap. A column filters the list.
 */
export default function DeadlineChart({
  days,
  today,
  selected,
  range,
  onSelect,
}: {
  days: { date: string; total: number }[];
  today: string;
  selected: string;
  /** Inclusive [from, to] days-left range to highlight (a rail bucket). */
  range: [number, number | null] | null;
  onSelect: (day: string) => void;
}) {
  const counts = new Map(days.map((d) => [d.date, d.total]));
  const peak = Math.max(1, ...days.map((d) => d.total));
  const later = days
    .filter((d) => daysBetween(today, d.date) >= SPAN)
    .reduce((sum, d) => sum + d.total, 0);
  const columns: ({ gap: true; key: string } | { gap: false; day: string })[] =
    [];
  for (const day of dayRange(today, SPAN)) {
    const parts = dayParts(day);
    if (parts.weekend && !counts.get(day)) {
      const last = columns[columns.length - 1];
      if (!last?.gap) columns.push({ gap: true, key: `gap-${day}` });
      continue;
    }
    columns.push({ gap: false, day });
  }
  return (
    <figure className={styles.chart}>
      <div
        className={styles.bars}
        role="group"
        aria-label="Konkursi pēc iesniegšanas termiņa"
      >
        {columns.map((column) => {
          if (column.gap)
            return (
              <span
                key={column.key}
                className={styles.gap}
                aria-hidden="true"
              />
            );
          const { day } = column;
          const total = counts.get(day) || 0;
          const left = daysBetween(today, day);
          const inWindow =
            !!range &&
            left >= range[0] &&
            (range[1] == null || left <= range[1]);
          const parts = dayParts(day);
          const height = total ? Math.max(3, (total / peak) * 100) : 0;
          return (
            <button
              key={day}
              type="button"
              className={styles.day}
              data-active={selected === day || inWindow || undefined}
              data-dim={(selected && selected !== day) || undefined}
              aria-pressed={selected === day}
              aria-label={`${dayHeading(day, today)}: ${number(total)} ${plural(total, "konkurss", "konkursi")}`}
              disabled={!total && selected !== day}
              onClick={() => onSelect(selected === day ? "" : day)}
              style={{ ["--h" as string]: `${height}%` }}
            >
              <b>{total ? number(total) : ""}</b>
              <i />
              <span
                className={styles.axis}
                data-monday={parts.weekday === 1 || undefined}
              >
                {parts.letter}
                <br />
                {parts.date}
                {(parts.date === 1 || day === today) && (
                  <span
                    className={parts.date === 1 ? undefined : styles.todayMonth}
                  >
                    . {parts.month}
                  </span>
                )}
              </span>
            </button>
          );
        })}
      </div>
      <figcaption>
        <span>Piedāvājumu iesniegšanas termiņi nākamajās piecās nedēļās</span>
        {later > 0 && (
          <span>
            vēlāk vēl {number(later)} {plural(later, "konkurss", "konkursi")}
          </span>
        )}
      </figcaption>
    </figure>
  );
}
