import CopyButton from "../copy-button";
import { classes } from "@design/facts-dialog";

export default function CopyableFact({
  label,
  value,
}: {
  label: string;
  value: string | null;
}) {
  return (
    <div className={classes.fact}>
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
