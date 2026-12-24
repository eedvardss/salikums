import Link from "next/link";
import { personsPublished } from "@shared/lib/publication";
export default function PersonNotFound() {
  return (
    <main id="main" className="state-page">
      <h1>Personas ieraksts nav atrasts.</h1>
      {personsPublished() ? (
        <Link href="/people" className="button primary">
          Meklēt personu
        </Link>
      ) : (
        <Link href="/" className="button primary">
          Meklēt uzņēmumu
        </Link>
      )}
    </main>
  );
}
