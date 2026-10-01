/** Coalesce failures without losing the last retry when the map is stationary. */
export function createMapRetry(refresh: () => void, interval = 30_000) {
  let retryAt = 0;
  let timer: ReturnType<typeof setTimeout> | undefined;
  let disposed = false;
  return {
    schedule() {
      if (disposed || timer !== undefined) return;
      timer = setTimeout(
        () => {
          timer = undefined;
          retryAt = Date.now() + interval;
          refresh();
        },
        Math.max(0, retryAt - Date.now()),
      );
    },
    dispose() {
      disposed = true;
      clearTimeout(timer);
      timer = undefined;
    },
  };
}
