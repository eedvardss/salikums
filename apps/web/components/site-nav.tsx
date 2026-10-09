"use client";

import Link from "next/link";
import { useLayoutEffect, useRef, useState } from "react";
import { usePathname } from "next/navigation";

export default function SiteNav() {
  const pathname = usePathname();
  const map = pathname === "/map";
  // /funding and /opportunities redirect to /projects before rendering.
  const within = (section: string) =>
    pathname === section || pathname.startsWith(`${section}/`);
  const projects = within("/projects");
  const procurement = within("/procurement");
  const companies =
    pathname === "/" ||
    pathname === "/companies" ||
    pathname === "/compare" ||
    pathname === "/screening" ||
    pathname === "/top" ||
    pathname === "/saved" ||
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
  }, [projects, companies, procurement, map]);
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
        href="/map"
        className="header-section"
        aria-current={map ? "page" : undefined}
      >
        Karte
      </Link>
      <Link
        href="/projects"
        className="header-section"
        aria-current={projects ? "page" : undefined}
      >
        Projekti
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
