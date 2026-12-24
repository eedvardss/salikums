import SiteLinks from "./site-links";
import styles from "./footer.module.css";

/** Phones only: wider pages carry these links at the foot of the left rail. */
export default function Footer() {
  return (
    <footer className={styles.footer}>
      <SiteLinks />
    </footer>
  );
}
