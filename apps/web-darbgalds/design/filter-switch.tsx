import Switch, { type SwitchOption } from "@/components/switch";
import styles from "./company-tab-ui.module.css";

export type FilterSwitchProps<T extends string> = {
  label: string;
  options: SwitchOption<T>[];
  value: T;
  onChange: (value: T) => void;
};

/** The choice above a list that narrows it down. */
export function FilterSwitch<T extends string>(props: FilterSwitchProps<T>) {
  return (
    <div className={styles.toolbar}>
      <Switch {...props} />
    </div>
  );
}
