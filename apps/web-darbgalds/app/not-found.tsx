import Link from "next/link";
import StatePage from "@/components/site/state-page";

export default function NotFound() {
  return (
    <StatePage
      title="Nav atrasts"
      heading="Šāda uzņēmuma vai lapas nav"
      actions={
        <Link href="/" className="button primary">
          Meklēt uzņēmumu
        </Link>
      }
    >
      Pārbaudi adresi vai reģistrācijas numuru, vai atrodi uzņēmumu meklētājā.
    </StatePage>
  );
}
