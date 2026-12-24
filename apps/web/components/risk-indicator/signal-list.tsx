import { ChevronDown, CircleAlert } from "lucide-react";
import type { Signal } from "@shared/lib/signals";
import { number } from "@shared/lib/format";
import { onPlainClick } from "@shared/lib/plain-click";
import highlights from "../financial-highlights.module.css";
import styles from "../risk-indicator.module.css";

/** Official sources that hold entries about the company, each linked to its tab. */
export function SignalList({
  signals,
  onOpenSection,
}: {
  signals: Signal[];
  onOpenSection: (key: string) => void;
}) {
  return (
    <section className={highlights.highlights} aria-labelledby="signals-title">
      <div className={highlights.heading}>
        <h2 id="signals-title">Signāli · {number(signals.length)}</h2>
      </div>
      <ul className={highlights.list}>
        {signals.map((signal) => (
          <li key={signal.key} data-tone="negative" className={styles.signal}>
            <CircleAlert
              size={15}
              aria-hidden={true}
              className={highlights.icon}
            />
            <span className={highlights.text}>{signal.text}</span>
            <span className={highlights.period}>{signal.source}</span>
            <a
              className={highlights.how}
              href={`?section=${signal.topic}#details`}
              onClick={(event) =>
                onPlainClick(event, () => onOpenSection(signal.topic))
              }
            >
              Skatīt
            </a>
          </li>
        ))}
      </ul>
      <details className={highlights.rest}>
        <summary>
          Kā aprēķināts
          <ChevronDown size={12} aria-hidden="true" />
        </summary>
        <p>
          Skaits ir avoti, kuros ir ieraksti — ne vērtējums. Ierakstu neesamība
          nenozīmē, ka riska nav.
        </p>
      </details>
    </section>
  );
}
