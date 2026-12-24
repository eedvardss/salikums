"use client";
import type { ReactNode } from "react";
import PaneHeader from "../workbench/pane-header";
import { PaneEmpty } from "../workbench/pane-parts";
import { SiteSections } from "../workbench/section-links";
import Workbench from "../workbench/workbench";

/** A page that has nothing to show: missing, failed or moved. */
export default function StatePage({
  title,
  heading,
  children,
  actions,
  failed = false,
}: {
  /** The page's name, such as "404". */
  title: string;
  heading: string;
  children?: ReactNode;
  actions: ReactNode;
  failed?: boolean;
}) {
  return (
    <Workbench railLabel="Sadaļas" workLabel={title} rail={<SiteSections />}>
      <PaneHeader title={title} />
      <PaneEmpty title={heading} actions={actions} failed={failed}>
        {children}
      </PaneEmpty>
    </Workbench>
  );
}
