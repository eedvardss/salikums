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
  return (
    <button
      type="button"
      onClick={flip}
      aria-label="Pārslēgt dizainu"
      style={{
        position: "fixed",
        right: 16,
        bottom: 16,
        zIndex: 200,
        minHeight: 36,
        padding: "0 14px",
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
