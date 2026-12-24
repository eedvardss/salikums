import Link from "next/link";
import { date } from "@shared/lib/format";
import {
  getLegalDocument,
  type LegalDocumentKey,
} from "@shared/lib/legal-content";

const routes = [
  ["privacy", "/privacy", "Privātums"],
  ["terms", "/terms", "Noteikumi"],
  ["cookies", "/cookies", "Sīkdatnes"],
  ["corrections", "/data-corrections", "Labot datus"],
] as const;

export default function LegalDocument({
  documentKey,
  children,
  sectionControls,
}: {
  documentKey: LegalDocumentKey;
  children?: React.ReactNode;
  /** Interactive controls shown under a section's text, keyed by section id. */
  sectionControls?: Record<string, React.ReactNode>;
}) {
  const document = getLegalDocument(documentKey);
  return (
    <main id="main" className="legal-page">
      <header>
        <h1>{document.title}</h1>
        <p>{document.description}</p>
        <p>Atjaunināts {date(document.updatedAt)}</p>
      </header>
      <nav className="legal-nav" aria-label="Juridiskā informācija">
        {routes.map(([key, href, label]) => (
          <Link
            key={key}
            href={href}
            aria-current={key === documentKey ? "page" : undefined}
          >
            {label}
          </Link>
        ))}
      </nav>
      {children}
      <div className="legal-body">
        {document.sections.map((section) => (
          <section
            key={section.id}
            id={section.id}
            aria-labelledby={`legal-${section.id}`}
          >
            <h2 id={`legal-${section.id}`}>{section.title}</h2>
            {section.paragraphs.map((paragraph, index) => (
              <p key={index}>{paragraph}</p>
            ))}
            {sectionControls?.[section.id]}
            {section.links?.length && (
              <nav className="legal-nav" aria-label={section.title}>
                {section.links.map((link) => (
                  <a
                    key={link.href}
                    href={link.href}
                    {...(link.href.startsWith("https://")
                      ? { target: "_blank", rel: "noreferrer" }
                      : {})}
                  >
                    {link.label}
                  </a>
                ))}
              </nav>
            )}
          </section>
        ))}
      </div>
    </main>
  );
}
