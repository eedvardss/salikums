import Link from "next/link";
import StatePage from "@/components/site/state-page";
import { personsPublished } from "@shared/lib/publication";

export default function PersonNotFound() {
  return (
    <StatePage
      title="Nav atrasts"
      heading="Personas ieraksts nav atrasts"
      actions={
        personsPublished() ? (
          <Link href="/people" className="button primary">
            Meklēt personu
          </Link>
        ) : (
          <Link href="/" className="button primary">
            Meklēt uzņēmumu
          </Link>
        )
      }
    >
      Atsauce var būt novecojusi vai nepilnīga.
    </StatePage>
  );
}
