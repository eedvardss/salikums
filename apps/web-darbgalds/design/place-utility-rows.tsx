import type { ReactNode } from "react";
import { Flame } from "lucide-react";
import { PropertySection } from "@shared/components/map-property-ui";

/** Tariffs and debts look like the property's other sections and rows. */
export {
  Disclosure as UtilityRow,
  Rows as UtilityFacts,
} from "@shared/components/map-property-ui";

export function UtilitySection({
  title,
  children,
}: {
  title: string;
  children: ReactNode;
}) {
  return (
    <PropertySection title={title} icon={Flame}>
      {children}
    </PropertySection>
  );
}
