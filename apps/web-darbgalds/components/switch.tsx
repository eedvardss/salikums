"use client";
import { number } from "@shared/lib/format";
import styles from "./switch.module.css";

export type SwitchOption<T extends string> = {
  value: T;
  label: string;
  count?: number;
};

/** A few choices side by side, one of them on: a chart's view, a list's filter. */
export default function Switch<T extends string>({
  label,
  options,
  value,
  onChange,
}: {
  /** What is being chosen, for screen readers. */
  label: string;
  options: SwitchOption<T>[];
  value: T;
  onChange: (value: T) => void;
}) {
  return (
    <div className={styles.switch} role="group" aria-label={label}>
      {options.map((option) => (
        <button
          key={option.value}
          type="button"
          aria-pressed={option.value === value}
          onClick={() => onChange(option.value)}
        >
          {option.label}
          {option.count != null && <small>{number(option.count)}</small>}
        </button>
      ))}
    </div>
  );
}
