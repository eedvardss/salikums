"use client";
export default function ErrorPage({ reset }: { reset: () => void }) {
  return (
    <main id="main" className="profile">
      <div className="search-message" role="alert">
        <h1>Neizdevās ielādēt pārskatu</h1>
        <button className="text-button" onClick={reset}>
          Mēģināt vēlreiz
        </button>
      </div>
    </main>
  );
}
