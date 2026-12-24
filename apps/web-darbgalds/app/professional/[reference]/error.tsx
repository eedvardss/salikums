"use client";
import StatePage from "@/components/site/state-page";

export default function ErrorPage({ reset }: { reset: () => void }) {
  return (
    <StatePage
      failed
      title="Kļūda"
      heading="Neizdevās ielādēt pārskatu"
      actions={
        <button type="button" className="button primary" onClick={reset}>
          Mēģināt vēlreiz
        </button>
      }
    />
  );
}
