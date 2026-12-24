import Link from "next/link";
import StatePage from "@/components/site/state-page";

export default function ContractNotFound() {
  return (
    <StatePage
      title="Nav atrasts"
      heading="Līguma dokuments nav atrasts"
      actions={
        <Link href="/procurement" className="button primary">
          Meklēt līgumu dokumentus
        </Link>
      }
    >
      Šī atsauce nav pieejama vietējā avota kopijā.
    </StatePage>
  );
}
