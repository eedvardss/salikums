import Link from "next/link";
export default function PersonNotFound() {
  return (
    <main id="main" className="state-page">
      <h1>Personas ieraksts nav atrasts.</h1>
      <Link href="/people" className="button primary">
        Meklēt personu
      </Link>
    </main>
  );
}
