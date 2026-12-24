import type { ReactNode } from "react";
import styles from "@design/legal-sections.module.css";
import {
  getLegalDocument,
  type LegalDocumentKey,
  type LegalSection,
} from "../lib/legal-content";
import type { TextSection } from "./text-section";

/** A legal document's sections as text; `controls` go under a section, by its id. */
export function legalSections(
  key: LegalDocumentKey,
  controls?: Record<string, ReactNode>,
): TextSection[] {
  return getLegalDocument(key).sections.map((section) => ({
    id: section.id,
    title: section.title,
    body: (
      <>
        {section.paragraphs.map((paragraph, index) => (
          <p key={index}>{paragraph}</p>
        ))}
        {controls?.[section.id]}
        <SectionLinks section={section} />
      </>
    ),
  }));
}

function SectionLinks({ section }: { section: LegalSection }) {
  if (!section.links?.length) return null;
  return (
    <nav className={styles.links} aria-label={section.title}>
      {section.links.map(({ href, label }) => (
        <a
          key={href}
          href={href}
          {...(href.startsWith("https://")
            ? { target: "_blank", rel: "noreferrer" }
            : {})}
        >
          {label}
        </a>
      ))}
    </nav>
  );
}
