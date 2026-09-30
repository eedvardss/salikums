"use client";

import Link from "next/link";
import { useLayoutEffect, useRef, useState } from "react";
import { usePathname } from "next/navigation";

export default function SiteNav() {
  const pathname = usePathname();
  const people =
    pathname === "/people" ||
    pathname.startsWith("/person/") ||
    pathname.startsWith("/professional/");
  const funding = pathname === "/funding" || pathname.startsWith("/funding/");
  const procurement =
    pathname === "/procurement" ||
    pathname.startsWith("/procurement/") ||
    pathname === "/opportunities";
  const companies =
    pathname === "/" ||
    pathname === "/companies" ||
    pathname === "/compare" ||
    pathname.startsWith("/company/");
  const nav = useRef<HTMLElement>(null);
  const [indicator, setIndicator] = useState<{
    left: number;
    width: number;
  } | null>(null);
  useLayoutEffect(() => {
    const element = nav.current;
    if (!element) return;
    const measure = () => {
      const active = element.querySelector<HTMLElement>(
        '[aria-current="page"]',
      );
      if (!active) {
        setIndicator(null);
        return;
      }
      const next = { left: active.offsetLeft, width: active.offsetWidth };
      setIndicator((current) =>
        current?.left === next.left && current.width === next.width
          ? current
          : next,
      );
    };
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(element);
    element.querySelectorAll("a").forEach((link) => observer.observe(link));
    return () => observer.disconnect();
  }, [people, funding, companies, procurement]);
  return (
    <nav
      ref={nav}
      className="site-nav"
      data-indicator-ready={!!indicator}
      aria-label="Galvenā navigācija"
    >
      <Link
        href="/companies"
        className="header-section"
        aria-current={companies ? "page" : undefined}
      >
        Uzņēmumi
      </Link>
      <Link
        href="/people"
        className="header-section"
        aria-current={people ? "page" : undefined}
      >
        Personas
      </Link>
      <Link
        href="/funding"
        className="header-section"
        aria-current={funding ? "page" : undefined}
      >
        Publiskā nauda
      </Link>
      <Link
        href="/procurement"
        className="header-section"
        aria-current={procurement ? "page" : undefined}
      >
        Iepirkumi
      </Link>
      {indicator && (
        <span
          className="site-nav-indicator"
          aria-hidden="true"
          style={{
            width: indicator.width,
            transform: `translateX(${indicator.left}px)`,
          }}
        />
      )}
    </nav>
  );
}
