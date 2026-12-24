import { useState, useTransition } from "react";
import { useRouter } from "next/navigation";
import type { Profile } from "../../lib/types";
import { comparisonKinds, comparisonUrl } from "../../lib/comparison";

/** The two compared companies, kept in the address, and the kind of reports they are compared by. */
export function useCompanyPair(left: Profile | null, right: Profile | null) {
  const router = useRouter();
  const [pending, startTransition] = useTransition();
  const { kinds, preferred } = comparisonKinds(
    left?.financials || [],
    right?.financials || [],
  );
  const [chosenKind, chooseKind] = useState(preferred);
  return {
    leftId: left?.company.registration_number,
    rightId: right?.company.registration_number,
    compare: (leftId?: string, rightId?: string) =>
      startTransition(() =>
        router.push(comparisonUrl(leftId, rightId), { scroll: false }),
      ),
    /** The next pair is loading. */
    pending,
    kinds,
    kind: kinds.includes(chosenKind) ? chosenKind : preferred,
    chooseKind,
  };
}
