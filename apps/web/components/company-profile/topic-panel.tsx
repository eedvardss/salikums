import type { ComponentProps } from "react";
import { TopicContent } from "@shared/components/company-profile/topic-content";

/**
 * One detail tab's panel. It stays mounted once opened and is only hidden while
 * another tab is open.
 */
export function TopicPanel({
  hidden,
  ...topic
}: ComponentProps<typeof TopicContent> & { hidden: boolean }) {
  return (
    <div
      role="tabpanel"
      id={`panel-${topic.topicKey}`}
      aria-labelledby={`tab-${topic.topicKey}`}
      hidden={hidden}
      className="centrs-panel"
    >
      <TopicContent {...topic} />
    </div>
  );
}
