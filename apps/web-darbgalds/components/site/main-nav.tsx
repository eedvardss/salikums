"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";

const sections = [
  {
    href: "/companies",
    label: "Uzņēmumi",
    paths: [
      "/companies",
      "/company",
      "/compare",
      "/top",
      "/people",
      "/person",
      "/professional",
    ],
  },
  { href: "/map", label: "Karte", paths: ["/map"] },
  { href: "/projects", label: "Projekti", paths: ["/projects"] },
  { href: "/procurement", label: "Iepirkumi", paths: ["/procurement"] },
];

/** Links to the main sections, with the current one marked. */
export default function MainNav({
  label,
  className,
}: {
  label: string;
  className?: string;
}) {
  const pathname = usePathname();
  const within = (path: string) =>
    pathname === path || pathname.startsWith(`${path}/`);
  return (
    <nav className={className} aria-label={label}>
      {sections.map(({ href, label, paths }) => (
        <Link
          key={href}
          href={href}
          aria-current={paths.some(within) ? "page" : undefined}
        >
          {label}
        </Link>
      ))}
    </nav>
  );
}
