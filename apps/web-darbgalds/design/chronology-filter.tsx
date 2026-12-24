import Switch from "@/components/switch";
import {
  categoryLabels,
  type ChronologyCategory,
} from "@shared/lib/chronology";
import styles from "./company-tab-ui.module.css";

/** Shows one kind of event, or all of them. */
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
    <div className={styles.toolbar}>
      <Switch
        label="Notikumu veidi"
        options={[
          { value: "", label: "Visi" },
          ...categories.map((key) => ({
            value: key,
            label: categoryLabels[key],
          })),
        ]}
        value={value}
        onChange={onChange}
      />
    </div>
  );
}
