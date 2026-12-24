"use client";
import Link from "next/link";
import StatePage from "@/components/site/state-page";

export default function ErrorPage({ reset }: { reset: () => void }) {
  return (
    <StatePage
      failed
      title="Kļūda"
      heading="Dati šobrīd nav pieejami"
      actions={
        <>
          <button type="button" className="button primary" onClick={reset}>
            Mēģināt vēlreiz
          </button>
          <Link className="button" href="/">
            Uz meklēšanu
          </Link>
        </>
      }
    >
      Mēģini vēlreiz pēc brīža.
    </StatePage>
  );
}
