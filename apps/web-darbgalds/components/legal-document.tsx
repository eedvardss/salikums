import type { ReactNode } from "react";
import { legalSections } from "@shared/components/legal-sections";
import { date } from "@shared/lib/format";
import {
  getLegalDocument,
  type LegalDocumentKey,
} from "@shared/lib/legal-content";
import TextPage from "./text-page";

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
