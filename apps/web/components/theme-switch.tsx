"use client";

import { useEffect, useState } from "react";
import { usePathname } from "next/navigation";

/** Review control: flips between the Balts design and the original look. Not rendered in production. */
export default function ThemeSwitch() {
  const pathname = usePathname();
  const [theme, setTheme] = useState<"balts" | "classic">("balts");
  useEffect(() => {
    setTheme(
      document.documentElement.dataset.theme === "classic"
        ? "classic"
        : "balts",
    );
  }, []);
  // Keep the review button clear of page content (the map fills the viewport, so it hides there).
  useEffect(() => {
    if (pathname === "/map") return;
    document.body.style.paddingBottom = "48px";
    return () => {
      document.body.style.paddingBottom = "";
    };
  }, [pathname]);
  function flip() {
    const next = theme === "balts" ? "classic" : "balts";
    try {
      localStorage.setItem("atlas-theme", next);
    } catch {}
    document.documentElement.dataset.theme = next;
    setTheme(next);
    if (pathname === "/")
      location.href = next === "classic" ? "/?variant=classic" : "/";
  }
  if (pathname === "/map") return null;
  return (
    <button
      type="button"
      onClick={flip}
      aria-label="Pārslēgt dizainu"
      style={{
        position: "fixed",
        left: 12,
        bottom: 12,
        zIndex: 200,
        minHeight: 30,
        padding: "0 12px",
        opacity: 0.55,
        border: 0,
        borderRadius: 999,
        background: "#1d1d1fe0",
        color: "#fff",
        font: "500 12px -apple-system, BlinkMacSystemFont, Arial, sans-serif",
        boxShadow: "0 8px 24px #0000004d",
        cursor: "pointer",
      }}
    >
      Dizains: {theme === "balts" ? "Balts" : "Klasiskais"}
    </button>
  );
}
