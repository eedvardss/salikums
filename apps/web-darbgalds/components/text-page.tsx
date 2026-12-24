import type { ReactNode } from "react";
import PaneHeader from "./workbench/pane-header";
import { RailContents } from "./workbench/rail";
import { AboutSections, type AboutPage } from "./workbench/section-links";
import Workbench from "./workbench/workbench";
import styles from "./text-page.module.css";

export type TextSection = { id: string; title: string; body: ReactNode };

/** A page made to be read: its headings on the left, one column of text. */
export default function TextPage({
  current,
  title,
  meta,
  lead,
  sections,
  side,
  sideLabel,
}: {
  current: AboutPage;
  title: string;
  meta?: string;
  lead: string;
  sections: TextSection[];
  side?: ReactNode;
  sideLabel?: string;
}) {
  return (
    <Workbench
      railLabel="Saturs"
      workLabel="Teksts"
      sideLabel={sideLabel}
      side={side}
      rail={
        <>
          <AboutSections current={current} />
          <RailContents
            sections={sections.map(({ id, title: label }) => ({ id, label }))}
          />
        </>
      }
    >
      <PaneHeader title={title} meta={meta} />
      <TextSections lead={lead} sections={sections} />
    </Workbench>
  );
}

/** The text itself, one titled section after another. */
function TextSections({
  lead,
  sections,
}: {
  lead?: string;
  sections: TextSection[];
}) {
  return (
    <div className={styles.text}>
      {lead && <p className={styles.lead}>{lead}</p>}
      {sections.map(({ id, title, body }) => (
        <section key={id} id={id} aria-labelledby={`${id}-title`}>
          <h2 id={`${id}-title`}>{title}</h2>
          {body}
        </section>
      ))}
    </div>
  );
}
