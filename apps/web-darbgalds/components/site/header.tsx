import Link from "next/link";
import MainNav from "./main-nav";
import Logo from "./logo";
import PhoneMenu from "./phone-menu";
import SiteSearch from "@shared/components/site/site-search";
import styles from "./header.module.css";

/** Site name, main links and company search; the links fold on phones. */
export default function Header() {
  return (
    <header className={styles.header}>
      <Link href="/" className={styles.brand} aria-label="Salikums sākumlapa">
        <Logo />
        Salikums
      </Link>
      <MainNav className={styles.links} label="Galvenā navigācija" />
      <SiteSearch />
      <PhoneMenu />
    </header>
  );
}
