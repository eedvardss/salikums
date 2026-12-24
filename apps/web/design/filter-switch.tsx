import { number } from "@shared/lib/format";
import styles from "./company-tab-ui.module.css";

/** The choice above a list that narrows it down, as a row of chips. */
export function FilterSwitch<T extends string>({
  label,
  options,
  value,
  onChange,
}: {
  label: string;
  options: { value: T; label: string; count: number }[];
  value: T;
  onChange: (value: T) => void;
}) {
  return (
    <div className={styles.filters} role="group" aria-label={label}>
      {options.map((option) => (
        <button
          key={option.value}
          type="button"
          aria-pressed={option.value === value}
          onClick={() => onChange(option.value)}
        >
          {option.label} <span>{number(option.count)}</span>
        </button>
      ))}
    </div>
  );
}
