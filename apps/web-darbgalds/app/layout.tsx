import type { Metadata } from "next";
import Footer from "@/components/site/footer";
import Header from "@/components/site/header";
import { PublicationProvider } from "@shared/components/publication-context";
import { personsPublished } from "@shared/lib/publication";
import "@fontsource-variable/ibm-plex-sans";
import "./styles/tokens.css";
import "./styles/base.css";
import "./styles/controls.css";
import "./styles/copy-button.css";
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
    <html lang="lv" className="site" data-scroll-behavior="smooth">
      <body>
        <PublicationProvider personsPublished={personsPublished()}>
          <a className="skip-link" href="#main">
            Pāriet uz saturu
          </a>
          <Header />
          <div className="site-content">{children}</div>
          <Footer />
        </PublicationProvider>
      </body>
    </html>
  );
}
