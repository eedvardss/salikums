import styles from "./financial-highlights.module.css";

/** The small heading over a list of findings, with the report it is about. */
export function SectionHeading({
  id,
  title,
  meta,
}: {
  id: string;
  title: string;
  meta?: string;
}) {
  return (
    <div className={styles.heading}>
      <h2 id={id}>{title}</h2>
      {meta && <span>{meta}</span>}
    </div>
  );
}
