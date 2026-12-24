"use client";
import { useEffect, useRef } from "react";
import { usePathname } from "next/navigation";
import MainNav from "./main-nav";
import styles from "./header.module.css";

/** The main links folded behind "Izvēlne" on phones; opening a page closes it. */
export default function PhoneMenu() {
  const menu = useRef<HTMLDetailsElement>(null);
  const pathname = usePathname();
  useEffect(() => {
    if (menu.current) menu.current.open = false;
  }, [pathname]);
  return (
    <details ref={menu} className={styles.menu}>
      <summary>Izvēlne</summary>
      <MainNav label="Izvēlne" />
    </details>
  );
}
