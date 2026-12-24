import { CircleAlert } from "lucide-react";
import { number, plural } from "@shared/lib/format";
import { onPlainClick } from "@shared/lib/plain-click";
import styles from "./signal-items.module.css";
import type { Overview } from "./use-overview";

/** The registers `companySignals` reads. */
const CHECKED = "UR, VID, PTAC un sankciju sarakstos";

export function signalsSentence({ signals }: Overview) {
  return signals.length
    ? `${number(signals.length)} ${plural(signals.length, "avotā ir ieraksts", "avotos ir ieraksti")}, kam pievērst uzmanību.`
    : `Brīdinošu ierakstu ${CHECKED} nav.`;
}

/** Official records to be aware of, each leading to its topic. */
export default function SignalItems({ overview }: { overview: Overview }) {
  const { signals, openTopic } = overview;
  return (
    <>
      {signals.length > 0 && (
        <ul className={styles.signals}>
          {signals.map((signal) => (
            <li key={signal.key}>
              <CircleAlert size={16} aria-hidden="true" />
              <a
                href={`?section=${signal.topic}#details`}
                onClick={(event) =>
                  onPlainClick(event, () => openTopic(signal.topic))
                }
              >
                {signal.text}
              </a>
              <small>{signal.source}</small>
            </li>
          ))}
        </ul>
      )}
      <p>
        {signals.length
          ? "Skaits ir avoti ar ierakstiem, nevis vērtējums."
          : "Ierakstu neesamība nenozīmē, ka riska nav."}
      </p>
    </>
  );
}
