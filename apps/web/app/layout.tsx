import type { Metadata } from "next";
import Link from "next/link";
import { ArrowUpRight } from "lucide-react";
import SiteNav from "@/components/site-nav";
import "./globals.css";
export const metadata: Metadata = {
  title: {
    default: "Company Atlas — Latvijas uzņēmumu dati",
    template: "%s · Company Atlas",
  },
  description:
    "Latvijas uzņēmumi, finanšu pārskati un saistības. Pārskatāmi atvērtie dati vienuviet.",
};
export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="lv" data-scroll-behavior="smooth">
      <body>
        <a className="skip-link" href="#main">
          Pāriet uz saturu
        </a>
        <header className="site-header">
          <div className="header-inner">
            <Link
              href="/"
              className="wordmark"
              aria-label="Company Atlas sākumlapa"
            >
              Company Atlas
            </Link>
            <span className="header-divider" />
            <SiteNav />
          </div>
        </header>
        <div className="site-content">{children}</div>
        <footer className="site-footer">
          <span>Company Atlas</span>
          <nav className="footer-links" aria-label="Datu avoti">
            <a href="https://data.gov.lv" target="_blank" rel="noreferrer">
              Atvērtie dati <ArrowUpRight size={13} />
            </a>
            <a href="https://info.ur.gov.lv" target="_blank" rel="noreferrer">
              Uzņēmumu reģistrs <ArrowUpRight size={13} />
            </a>
          </nav>
        </footer>
      </body>
    </html>
  );
}
