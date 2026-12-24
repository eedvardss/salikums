import { type FundingDetail, unlinkedParticipants } from "../../lib/funding";
import { companiesWithRoles, type MoneyTrail } from "../../lib/public-money";
import { useGrowingList } from "../use-growing-list";

/** Who takes part in a project, and the sources its money is published in. */
export function useMoneyTrail(project: FundingDetail) {
  const { data: trail, ...list } = useGrowingList({
    url: `/api/v1/funding/${project.id}/trail`,
    listOf: (trail: MoneyTrail) => trail.participants,
    withList: (trail, participants) => ({ ...trail, participants }),
    itemKey: "registration_number",
    messages: {
      load: "Projekta saistību ierakstus neizdevās ielādēt.",
      loadEmpty: "Projekta saistību ieraksti nav pieejami.",
      loadMore: "Nākamos saistību ierakstus neizdevās ielādēt.",
      loadMoreEmpty: "Nākamie saistību ieraksti nav pieejami.",
    },
  });
  return {
    ...list,
    trail,
    // The project already names its participants while the trail loads.
    companies:
      trail?.participants.items || companiesWithRoles(project.participants),
    unlinked: unlinkedParticipants(project),
  };
}
export type MoneyTrailState = ReturnType<typeof useMoneyTrail>;
