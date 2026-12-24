import type { ReactNode } from "react";
import skeleton from "@design/scroll-results.module.css";
import PaneHeader from "./pane-header";
import Workbench from "./workbench";

/** The page's frame while its data is on the way, so nothing jumps after. */
export default function LoadingFrame({
  title,
  message,
  rail,
}: {
  title: string;
  message: string;
  rail?: ReactNode;
}) {
  return (
    <Workbench railLabel="Sadaļas" workLabel={title} rail={rail}>
      <PaneHeader title={title} meta={message} />
      <div aria-hidden="true">
        {Array.from({ length: 8 }, (_, row) => (
          <div className={skeleton.row} key={row}>
            <span />
            <span />
          </div>
        ))}
      </div>
    </Workbench>
  );
}
