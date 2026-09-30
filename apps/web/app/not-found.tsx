import Link from "next/link";
export default function NotFound() {
  return (
    <main id="main" className="state-page">
      <h1>Šeit uzņēmuma nav.</h1>
      <p>Pārbaudi reģistrācijas numuru vai atrodi uzņēmumu meklētājā.</p>
      <Link href="/" className="button primary">
        Meklēt uzņēmumu
      </Link>
    </main>
  );
}
