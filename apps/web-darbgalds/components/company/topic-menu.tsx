import type { Profile } from "@shared/lib/types";
import { RailNav } from "../workbench/rail";
import { topicGroups } from "./topics";

/** Every topic by group, with the overview on top; one is always open. */
export default function TopicMenu({
  data,
  topic,
  onChoose,
}: {
  data: Profile;
  topic: string | null;
  onChoose: (key: string | null) => void;
}) {
  const overview = {
    href: `/company/${data.company.registration_number}`,
    label: "Pārskats",
    current: topic === null,
    onOpen: () => onChoose(null),
  };
  return topicGroups(data).map((group, index) => (
    <RailNav
      key={group.title}
      title={group.title}
      links={[
        ...(index === 0 ? [overview] : []),
        ...group.topics.map(({ key, label, count }) => ({
          href: `?section=${key}`,
          label,
          count,
          current: topic === key,
          onOpen: () => onChoose(key),
        })),
      ]}
    />
  ));
}
