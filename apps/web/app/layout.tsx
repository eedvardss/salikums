import type { Metadata } from "next";
import Link from "next/link";
import SiteNav from "@/components/site-nav";
import SiteSearch from "@/components/site-search";
import OtherDesignLink from "@shared/components/other-design-link";
import { PublicationProvider } from "@shared/components/publication-context";
import { personsPublished } from "@shared/lib/publication";
// Base styles, split by area; the order is the cascade order.
import "./styles/base.css";
import "./styles/search.css";
import "./styles/company.css";
import "./styles/select.css";
import "./styles/company-people.css";
import "./styles/copy-button.css";
import "./styles/person.css";
import "./styles/company-sections.css";
import "./styles/relationships.css";
import "./styles/compare.css";
import "./styles/discovery-funding.css";
// The Centrs design, split by area; the order is the cascade order.
import "./styles/centrs/foundation.css";
import "./styles/centrs/company-page.css";
import "./styles/centrs/dialogs.css";
import "./styles/centrs/select.css";
import "./styles/centrs/company-page-responsive.css";
import "./styles/centrs/reduced-motion.css";
import "./styles/centrs/company-figures.css";
import "./styles/centrs/income-chart.css";
import "./styles/centrs/registry.css";
import "./styles/centrs/competitors.css";
import "./styles/centrs/company-chart-column.css";
import "./atlas.css";
// The Balts theme, split by area; the order is the cascade order.
import "./styles/balts/base.css";
import "./styles/balts/surfaces.css";
import "./styles/balts/pages.css";
import "./styles/balts/phone.css";
import "./styles/balts/compare-procurement-forms.css";
import "./styles/balts/person-companies.css";
import "./styles/balts/search-map-graph.css";
import "./styles/balts/filters.css";
import "./styles/balts/refinement.css";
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
      <body>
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
              <OtherDesignLink>Darbgalda dizains</OtherDesignLink>
            </nav>
          </footer>
        </PublicationProvider>
      </body>
    </html>
  );
}
