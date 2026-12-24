import Select, { type SelectOption } from "@shared/components/select";

/** A menu with its label above, as wide as its column. */
export default function SelectField({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: string;
  options: SelectOption[];
  onChange: (value: string) => void;
}) {
  return (
    <div className="field">
      <span>{label}</span>
      <Select
        label={label}
        value={value}
        options={options}
        onValueChange={onChange}
      />
    </div>
  );
}
