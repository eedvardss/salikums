/** Page-lifetime snapshots: map movement and visibility changes never evict data. */
export function createMapSnapshotCache<T>(
  fetchSnapshot: (url: string) => Promise<T>,
) {
  const entries = new Map<string, Promise<T>>();
  const resolved = new Map<string, T>();
  return {
    peek(url: string): T | undefined {
      return resolved.get(url);
    },
    load(url: string): Promise<T> {
      const existing = entries.get(url);
      if (existing) return existing;
      const pending = fetchSnapshot(url)
        .then((data) => {
          resolved.set(url, data);
          return data;
        })
        .catch((error) => {
          entries.delete(url); // A failed first attempt can be retried explicitly.
          throw error;
        });
      entries.set(url, pending);
      return pending;
    },
  };
}

type Source<T> = { setData(data: T): unknown };
/** Re-running an effect must not send the same geometry through the worker again. */
export function createSnapshotPublisher<T>() {
  const published = new WeakMap<Source<T>, T>();
  return (source: Source<T>, data: T) => {
    if (published.get(source) === data) return;
    source.setData(data);
    published.set(source, data);
  };
}
