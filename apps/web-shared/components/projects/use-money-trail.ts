import type { FundingDetail } from "../../lib/funding";
import { companiesWithRoles, type MoneyTrail } from "../../lib/public-money";
import { useGrowingList } from "../use-growing-list";

/** Who takes part in a project and the money published about it, page by page. */
export function useMoneyTrail(project: FundingDetail) {
  const trail = useGrowingList({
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
    ...trail,
    /** The project already names its participants while the trail loads. */
    companies:
      trail.data?.participants.items ||
      companiesWithRoles(project.participants),
  };
}
