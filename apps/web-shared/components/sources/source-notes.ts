import { companyNotes } from "./company-notes";
import { licenceNotes } from "./licence-notes";
import { mapNotes } from "./map-notes";
import { publicMoneyNotes } from "./public-money-notes";

/** Every source the site uses: what it covers, how it is dated and its terms. */
export const sourceNotes = [
  ...companyNotes,
  ...publicMoneyNotes,
  ...mapNotes,
  ...licenceNotes,
];
