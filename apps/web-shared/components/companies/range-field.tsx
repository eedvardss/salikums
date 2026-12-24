import styles from "@design/range-field.module.css";

/** A "from – to" pair of numbers. */
export default function RangeField({
  legend,
  name,
  min,
  max,
  onMinChange,
  onMaxChange,
}: {
  legend: string;
  /** The legend without its unit, for the inputs' own labels. */
  name: string;
  min: string;
  max: string;
  onMinChange: (value: string) => void;
  onMaxChange: (value: string) => void;
}) {
  return (
    <fieldset className={styles.field}>
      <legend>{legend}</legend>
      <div className={styles.range}>
        <input
          aria-label={`${name} no`}
          type="number"
          min="0"
          step="any"
          value={min}
          onChange={(event) => onMinChange(event.target.value)}
          placeholder="No"
        />
        <span>–</span>
        <input
          aria-label={`${name} līdz`}
          type="number"
          min="0"
          step="any"
          value={max}
          onChange={(event) => onMaxChange(event.target.value)}
          placeholder="Līdz"
        />
      </div>
    </fieldset>
  );
}
