/** Publish independent map sources immediately; cancelled clicks never update the UI. */
export async function settleMapSources<T>(
  requests: Record<string, Promise<T>>,
  signal: AbortSignal,
  publish: (key: string, value: T) => void,
): Promise<string[]> {
  const results = await Promise.all(
    Object.entries(requests).map(async ([key, request]) => {
      try {
        const value = await request;
        if (!signal.aborted) publish(key, value);
        return null;
      } catch {
        return key;
      }
    }),
  );
  return results.filter((key): key is string => key !== null);
}

/** Keep a full layer selection below the backend's four-request admission limit. */
export async function loadMapViewports(
  jobs: (() => Promise<void>)[],
  signal: AbortSignal,
) {
  let next = 0;
  const failures: { index: number; error: unknown }[] = [];
  await Promise.all(
    Array.from({ length: Math.min(3, jobs.length) }, async () => {
      while (!signal.aborted && next < jobs.length) {
        const index = next++;
        try {
          await jobs[index]();
        } catch (error) {
          if (!signal.aborted) failures.push({ index, error });
        }
      }
    }),
  );
  return failures.sort((a, b) => a.index - b.index);
}
