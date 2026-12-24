"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { ArrowRight, Menu, X } from "lucide-react";

/** The homepage's own header; its links fold into a menu on phones. */
export default function LandingHeader() {
  const [menuOpen, setMenuOpen] = useState(false);
  const menuButton = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (!menuOpen) return;
    const outside = (event: PointerEvent) => {
      if (
        event.target instanceof Element &&
        !event.target.closest(".lp-navigation, .lp-menu-button")
      )
        setMenuOpen(false);
    };
    const escape = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      setMenuOpen(false);
      menuButton.current?.focus({ preventScroll: true });
    };
    document.addEventListener("pointerdown", outside);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("pointerdown", outside);
      document.removeEventListener("keydown", escape);
    };
  }, [menuOpen]);
  return (
    <header className="lp-header">
      <Link href="/" className="lp-brand" aria-label="Salikums sākumlapa">
        <img src="/brand/salikums.svg" alt="" width={29} height={29} />
        Salikums
      </Link>
      <Link className="lp-header-map" href="/map">
        Karte <ArrowRight size={16} aria-hidden="true" />
      </Link>
      <button
        ref={menuButton}
        className="lp-menu-button"
        aria-label={menuOpen ? "Aizvērt izvēlni" : "Atvērt izvēlni"}
        aria-expanded={menuOpen}
        aria-controls="lp-navigation"
        onClick={() => setMenuOpen(!menuOpen)}
      >
        {menuOpen ? <X size={19} /> : <Menu size={19} />}
        <span>Izvēlne</span>
      </button>
      <nav
        id="lp-navigation"
        className="lp-navigation"
        data-open={menuOpen}
        aria-label="Galvenā navigācija"
      >
        <Link href="/companies">Uzņēmumi</Link>
        <Link href="/map" data-map="">
          Karte
        </Link>
        <Link href="/projects">Projekti</Link>
        <Link href="/procurement">Iepirkumi</Link>
      </nav>
    </header>
  );
}
