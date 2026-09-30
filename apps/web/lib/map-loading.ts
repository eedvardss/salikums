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
