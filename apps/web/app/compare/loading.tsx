export default function Loading() {
  return (
    <main id="main" className="profile" aria-busy="true">
      <h1>Uzņēmumu salīdzinājums</h1>
      <p className="loading-inline" role="status">
        Ielādē salīdzinājumu…
      </p>
    </main>
  );
}
