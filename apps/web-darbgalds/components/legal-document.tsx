import type { ReactNode } from "react";
import { date } from "@shared/lib/format";
import {
  getLegalDocument,
  type LegalDocumentKey,
  type LegalSection,
} from "@shared/lib/legal-content";
import TextPage, { type TextSection } from "./text-page";
import styles from "./text-page.module.css";

/** The document's sections as text; `controls` go under a section, by its id. */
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

/** Privacy, terms and cookies: one document, read section by section. */
export default function LegalDocument({
  documentKey,
  controls,
}: {
  documentKey: Exclude<LegalDocumentKey, "corrections">;
  controls?: Record<string, ReactNode>;
}) {
  const { title, description, updatedAt } = getLegalDocument(documentKey);
  return (
    <TextPage
      current={documentKey}
      title={title}
      meta={`Atjaunināts ${date(updatedAt)}`}
      lead={description}
      sections={legalSections(documentKey, controls)}
    />
  );
}
