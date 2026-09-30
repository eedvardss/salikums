import CopyButton from "./copy-button";

export default function CopyableFact({
  label,
  value,
}: {
  label: string;
  value: string | null;
}) {
  return (
    <div className="copyable-fact">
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
