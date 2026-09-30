"use client";
import Link from "next/link";
export default function ErrorPage({
  reset,
}: {
  error: Error;
  reset: () => void;
}) {
  return (
    <main id="main" className="state-page">
      <h1>Dati šobrīd nav pieejami.</h1>
      <div className="actions">
        <button className="button primary" onClick={reset}>
          Mēģināt vēlreiz
        </button>
        <Link className="button" href="/">
          Uz meklēšanu
        </Link>
      </div>
    </main>
  );
}
