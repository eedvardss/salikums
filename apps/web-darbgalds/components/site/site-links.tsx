import Link from "next/link";
import LogOut from "@shared/components/log-out";
import OtherDesignLink from "@shared/components/other-design-link";
import styles from "./site-links.module.css";

/** Sources, terms and corrections: at the foot of every page. */
export default function SiteLinks({ className = "" }: { className?: string }) {
  return (
    <nav
      className={`${styles.links} ${className}`}
      aria-label="Vietnes informācija"
    >
      <Link href="/sources">Datu avoti</Link>
      <Link href="/data-corrections">Labot datus</Link>
      <Link href="/privacy">Privātums</Link>
      <Link href="/terms">Noteikumi</Link>
      <OtherDesignLink>Sākotnējais dizains</OtherDesignLink>
      <LogOut />
    </nav>
  );
}
