import {
  categoryLabels,
  type ChronologyCategory,
} from "@shared/lib/chronology";
import styles from "./chronology.module.css";

/** The legend of event kinds; pressing one shows only that kind, pressing it again all. */
export function CategoryFilter({
  categories,
  value,
  onChange,
}: {
  categories: ChronologyCategory[];
  /** Empty shows every kind. */
  value: ChronologyCategory | "";
  onChange: (value: ChronologyCategory | "") => void;
}) {
  return (
    <div className={styles.legend} role="group" aria-label="Notikumu veidi">
      {categories.map((key) => (
        <button
          key={key}
          type="button"
          data-category={key}
          aria-pressed={value === key}
          onClick={() => onChange(value === key ? "" : key)}
        >
          {categoryLabels[key]}
        </button>
      ))}
    </div>
  );
}
