"use client";
import { Suspense, type ReactNode } from "react";
import { useSearchParams } from "next/navigation";
import { usePersonsPublished } from "@shared/components/publication-context";
import { RailNav } from "./rail";

const validCompany = (id: string | null) =>
  id && /^[0-9]{11}$/.test(id) ? id : "";

type FromAddress = (params: URLSearchParams) => ReactNode;

function ReadAddress({ children }: { children: FromAddress }) {
  return children(new URLSearchParams(useSearchParams()));
}

/** Links that carry the page's filters over; plain ones while a page is prerendered. */
function WithAddress({ children }: { children: FromAddress }) {
  return (
    <Suspense fallback={children(new URLSearchParams())}>
      <ReadAddress>{children}</ReadAddress>
    </Suspense>
  );
}

/** The ways to look at companies and the people behind them. */
export function CompanySections({
  current,
}: {
  current: "companies" | "top" | "compare" | "people" | null;
}) {
  const people = usePersonsPublished();
  return (
    <RailNav
      title="Uzņēmumi"
      links={[
        {
          href: "/companies",
          label: "Uzņēmumu atlase",
          current: current === "companies",
        },
        { href: "/top", label: "TOP uzņēmumi", current: current === "top" },
        {
          href: "/compare",
          label: "Salīdzināšana",
          current: current === "compare",
        },
        ...(people
          ? [
              {
                href: "/people",
                label: "Personas",
                current: current === "people",
              },
            ]
          : []),
      ]}
    />
  );
}

/** The ways to look at public procurement; a chosen company carries over. */
export function ProcurementSections({
  current,
}: {
  current: "tenders" | "contracts" | "market" | null;
}) {
  return (
    <WithAddress>
      {(params) => {
        // The same company is a contract's party and a tender's buyer.
        const company = validCompany(
          params.get(current === "tenders" ? "buyer" : "company"),
        );
        return (
          <RailNav
            title="Iepirkumi"
            links={[
              {
                href: `/procurement/tenders${company ? `?buyer=${company}` : ""}`,
                label: "Atvērtie konkursi",
                current: current === "tenders",
              },
              {
                href: `/procurement${company ? `?company=${company}` : ""}`,
                label: "Līgumu dokumenti",
                current: current === "contracts",
              },
              {
                href: "/procurement/market",
                label: "Tirgus pa jomām",
                current: current === "market",
              },
              // Announced ahead by EU projects, before they become tenders.
              { href: "/projects/opportunities", label: "Plānotie iepirkumi" },
            ]}
          />
        );
      }}
    </WithAddress>
  );
}

/** The ways to look at EU-funded projects; the search and company carry over. */
export function ProjectSections({
  current,
}: {
  current: "projects" | "overview" | "opportunities" | null;
}) {
  return (
    <WithAddress>
      {(params) => {
        const context = new URLSearchParams();
        const q = params.get("q")?.trim().slice(0, 200);
        const company = validCompany(params.get("company"));
        if (q) context.set("q", q);
        if (company) context.set("company", company);
        const query = context.size ? `?${context}` : "";
        return (
          <RailNav
            title="Projekti"
            links={[
              {
                href: `/projects${query}`,
                label: "ES fondu projekti",
                current: current === "projects",
              },
              {
                href: "/projects?view=overview",
                label: "Finansējuma kopskats",
                current: current === "overview",
              },
              {
                href: `/projects/opportunities${query}`,
                label: "Plānotie iepirkumi",
                current: current === "opportunities",
              },
            ]}
          />
        );
      }}
    </WithAddress>
  );
}

/** The site's main lists, for pages that belong to none of them. */
export function SiteSections() {
  const people = usePersonsPublished();
  return (
    <RailNav
      title="Atvērt"
      links={[
        { href: "/map", label: "Karte" },
        { href: "/companies", label: "Uzņēmumu atlase" },
        { href: "/top", label: "TOP uzņēmumi" },
        { href: "/compare", label: "Salīdzināšana" },
        ...(people ? [{ href: "/people", label: "Personas" }] : []),
        { href: "/procurement/tenders", label: "Atvērtie konkursi" },
        { href: "/projects", label: "ES fondu projekti" },
      ]}
    />
  );
}

const aboutLinks = [
  { page: "sources", href: "/sources", label: "Datu avoti" },
  { page: "corrections", href: "/data-corrections", label: "Labot datus" },
  { page: "privacy", href: "/privacy", label: "Privātums" },
  { page: "terms", href: "/terms", label: "Noteikumi" },
  { page: "cookies", href: "/cookies", label: "Sīkdatnes" },
] as const;

export type AboutPage = (typeof aboutLinks)[number]["page"];

/** Where the data comes from and on what terms. */
export function AboutSections({ current }: { current: AboutPage }) {
  return (
    <RailNav
      title="Par Salikums"
      links={aboutLinks.map(({ page, href, label }) => ({
        href,
        label,
        current: page === current,
      }))}
    />
  );
}
