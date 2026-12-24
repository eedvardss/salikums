import CopyButton from "./copy-button";
import styles from "./company-profile/facts-dialog.module.css";

export default function CopyableFact({
  label,
  value,
}: {
  label: string;
  value: string | null;
}) {
  return (
    <div className={styles.fact}>
      <dt>{label}</dt>
      <dd>
        {value || "—"}
        {value && value !== "—" && (
          <CopyButton row value={value} label={`Kopēt: ${label}`} />
        )}
      </dd>
    </div>
  );
}
