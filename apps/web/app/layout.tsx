import type { Metadata } from "next";
import Link from "next/link";
import SiteNav from "@/components/site-nav";
import SiteSearch from "@/components/site-search";
import { PublicationProvider } from "@/components/publication-context";
import { personsPublished } from "@/lib/publication";
import "./globals.css";
import "./centrs.css";
import "./atlas.css";
import "./balts.css";
export const metadata: Metadata = {
  title: {
    default: "Salikums — Latvijas uzņēmumu dati",
    template: "%s · Salikums",
  },
  description:
    "Latvijas uzņēmumi, finanšu pārskati un saistības. Pārskatāmi atvērtie dati vienuviet.",
};
export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html
      lang="lv"
      data-scroll-behavior="smooth"
      data-theme="balts"
      suppressHydrationWarning
    >
      <head>
        <script
          dangerouslySetInnerHTML={{
            __html:
              'try{if(localStorage.getItem("atlas-theme")==="classic")document.documentElement.dataset.theme="classic"}catch(e){}',
          }}
        />
      </head>
      <body
        style={
          {
            "--atlas-font":
              process.env.NODE_ENV === "production" &&
              process.env.ATLAS_FONT_LICENSED !== "true"
                ? "Arial, sans-serif"
                : '"ABC Areal", Arial, sans-serif',
          } as React.CSSProperties
        }
      >
        <PublicationProvider personsPublished={personsPublished()}>
          <a className="skip-link" href="#main">
            Pāriet uz saturu
          </a>
          <header className="site-header">
            <div className="header-inner">
              <Link
                href="/"
                className="wordmark"
                aria-label="Salikums sākumlapa"
              >
                <img src="/brand/salikums.svg" alt="" width={26} height={26} />
                Salikums
              </Link>
              <SiteNav />
              <SiteSearch />
            </div>
          </header>
          <div className="site-content">{children}</div>
          <footer className="site-footer">
            <span className="footer-brand">
              <img src="/brand/salikums.svg" alt="" width={18} height={18} />
              Salikums
            </span>
            <nav className="footer-links" aria-label="Vietnes informācija">
              <Link href="/sources">Datu avoti</Link>
              <Link href="/privacy">Privātums</Link>
              <Link href="/terms">Noteikumi</Link>
              <Link href="/data-corrections">Labot datus</Link>
            </nav>
          </footer>
        </PublicationProvider>
      </body>
    </html>
  );
}
