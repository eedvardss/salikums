import Link from "next/link";

export default function ContractNotFound() {
  return (
    <main id="main" className="browse-page">
      <h1>Līguma dokuments nav atrasts.</h1>
      <p>Šī atsauce nav pieejama vietējā avota kopijā.</p>
      <Link href="/procurement">Meklēt līgumu dokumentus →</Link>
    </main>
  );
}
