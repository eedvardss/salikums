/**
 * Loads a company's relationship network level by level, lays it out, and
 * holds the shown view and its selected card. Each level is fetched and laid
 * out once per mount (again only when the canvas width calls for another
 * layout); the next level is prefetched while the user reads.
 */
import {
  useCallback,
  useEffect,
  useEffectEvent,
  useRef,
  useState,
  type RefObject,
} from "react";
import type { Network } from "@shared/lib/types";
import {
  layoutFitsWidth,
  ownershipLayout,
  type OwnershipLayout,
} from "@shared/lib/network-layout";
import { fetchNetwork, relationshipsUrl } from "@shared/lib/network-source";

export type NetworkView = { data: Network; layout: OwnershipLayout };

const LOAD_FAILURE = "Neizdevās ielādēt saistības.";
const LAYOUT_FAILURE = "Neizdevās izkārtot saistības. Mēģini vēlreiz.";

/** The width the graph is laid out for: the canvas once it is shown. */
const availableWidth = (canvasRef: RefObject<HTMLDivElement | null>) =>
  canvasRef.current?.clientWidth || window.innerWidth;

export function useNetworkView({
  id,
  root,
  showPeople,
  depth,
  canvasRef,
  setZoom,
}: {
  id: string;
  root: string;
  showPeople: boolean;
  depth: number;
  canvasRef: RefObject<HTMLDivElement | null>;
  /** Reset to 100% whenever a newly loaded level replaces the view. */
  setZoom: (zoom: number) => void;
}) {
  const levels = useRef(new Map<number, Promise<NetworkView>>());
  const [view, setView] = useState<NetworkView | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [attempt, setAttempt] = useState(0);
  const [canvasWidth, setCanvasWidth] = useState<number | null>(null);
  const [refit, setRefit] = useState(0);
  // Only the latest load or selection may replace the view.
  const request = useRef(0);
  // Repeats the layout that failed; null when the error is a failed load.
  const failedLayout = useRef<(() => void) | null>(null);
  const data = view?.data || null;

  const load = useCallback(
    (level: number) => {
      const width = availableWidth(canvasRef);
      const layOut = (network: Network) =>
        ownershipLayout(network, root, width, null, showPeople);
      let pending = levels.current.get(level);
      if (!pending) {
        pending = fetchNetwork(relationshipsUrl(id, level))
          .then(async (network) => ({
            data: network,
            layout: await layOut(network),
          }))
          .catch((error) => {
            levels.current.delete(level);
            throw error;
          });
        levels.current.set(level, pending);
      }
      // A level laid out for a canvas of another width is laid out again.
      return pending.then(async (cached) => {
        if (layoutFitsWidth(cached.layout, width)) return cached;
        const fresh = { data: cached.data, layout: await layOut(cached.data) };
        levels.current.set(level, Promise.resolve(fresh));
        return fresh;
      });
    },
    [id, root, showPeople, canvasRef],
  );

  useEffect(() => {
    let current = true;
    request.current++;
    failedLayout.current = null;
    setLoading(true);
    setError("");
    load(depth)
      .then((result) => {
        if (!current) return;
        setView(result);
        setSelected(null);
        setZoom(1);
      })
      .catch(() => {
        if (current) setError(LOAD_FAILURE);
      })
      .finally(() => {
        if (current) setLoading(false);
      });
    return () => {
      current = false;
    };
  }, [depth, attempt, load, setZoom]);

  useEffect(() => {
    if (!data?.can_expand || loading) return;
    const timer = setTimeout(() => {
      void load(data.depth + 1).catch(() => {});
    }, 300);
    return () => clearTimeout(timer);
  }, [data, loading, load]);

  // The canvas is rendered with the first view; follow its width from then on.
  const shown = view !== null;
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!shown || !canvas) return;
    const observer = new ResizeObserver(() =>
      setCanvasWidth(availableWidth(canvasRef)),
    );
    observer.observe(canvas);
    return () => observer.disconnect();
  }, [shown, canvasRef]);

  /** Lays the network out again with `expanded` opened. Resolves to null when
   * layout fails (and reports it, with `again` as the retry) or a newer load
   * or selection superseded it. */
  const layoutWith = async (
    network: Network,
    expanded: string | null,
    again?: () => void,
  ) => {
    const own = ++request.current;
    const layout = await ownershipLayout(
      network,
      root,
      availableWidth(canvasRef),
      expanded,
      showPeople,
    ).catch(() => {
      if (own === request.current) {
        failedLayout.current = again ?? null;
        setError(LAYOUT_FAILURE);
      }
      return null;
    });
    return layout && own === request.current ? layout : null;
  };

  const showSelection = (next: string | null, nextView: NetworkView) => {
    failedLayout.current = null;
    setError(""); // a successful layout replaces an earlier layout failure
    setSelected(next);
    setView(nextView);
  };

  // A canvas resized across the narrow width gets the shown view laid out
  // again, keeping the open card.
  const fitToCanvas = useEffectEvent(async (shownView: NetworkView) => {
    const layout = await layoutWith(shownView.data, selected, () =>
      setRefit((n) => n + 1),
    );
    if (layout) showSelection(selected, { data: shownView.data, layout });
  });
  useEffect(() => {
    if (
      !view ||
      loading ||
      canvasWidth === null ||
      layoutFitsWidth(view.layout, canvasWidth)
    )
      return;
    void fitToCanvas(view);
  }, [view, loading, canvasWidth, refit]);

  return {
    data,
    layout: view?.layout || null,
    selected,
    error,
    loading,
    /** Repeats a failed layout, or reloads the level after a failed load. */
    retry: () => {
      const again = failedLayout.current;
      failedLayout.current = null;
      setError("");
      if (again) again();
      else setAttempt((n) => n + 1);
    },
    layoutWith,
    showSelection,
  };
}
