"use client";
import Switch from "./switch";
import styles from "./map-travel-controls.module.css";

type Props = {
  minutes: number;
  mode: "foot" | "car";
  onMinutesChange: (minutes: number) => void;
  onModeChange: (mode: "foot" | "car") => void;
};

export function MapTravelControls({
  minutes,
  mode,
  onMinutesChange,
  onModeChange,
}: Props) {
  return (
    <div className={styles.controls}>
      <Switch
        label="Pārvietošanās veids"
        value={mode}
        options={[
          { value: "foot", label: "Kājām" },
          { value: "car", label: "Ar auto" },
        ]}
        onChange={onModeChange}
      />
      <label className={styles.duration}>
        <span>
          Laiks <strong>{minutes} min</strong>
        </span>
        <input
          aria-label="Ceļā pavadītais laiks"
          type="range"
          min="5"
          max="30"
          step="1"
          value={minutes}
          onChange={(event) => onMinutesChange(Number(event.target.value))}
        />
        <small aria-hidden="true">
          <span>5 min</span>
          <span>30 min</span>
        </small>
      </label>
    </div>
  );
}
