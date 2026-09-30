export default function Loading() {
  return (
    <main
      id="main"
      className="profile loading-profile"
      aria-busy="true"
      aria-label="Ielādē uzņēmuma datus"
    >
      <div className="skeleton skeleton-short" />
      <div className="skeleton skeleton-title" />
      <div className="skeleton skeleton-line" />
      <div className="loading-metrics">
        {[1, 2, 3, 4].map((i) => (
          <div className="skeleton skeleton-metric" key={i} />
        ))}
      </div>
      <div className="skeleton skeleton-table" />
    </main>
  );
}
