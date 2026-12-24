/** Controls above the relationship graph: depth, node counts and zoom. */
import {
  LoaderCircle,
  LocateFixed,
  Maximize2,
  Minus,
  Plus,
} from "lucide-react";
import type { Network } from "@shared/lib/types";
import { MAX_ZOOM, MIN_ZOOM } from "@shared/lib/network-camera";
import { depthSteps } from "@shared/lib/network-graph";
import {
  expandDepthTitle,
  networkSummary,
  zoomPercent,
} from "@shared/lib/network-labels";

export default function NetworkToolbar({
  network,
  setDepth,
  loading,
  counts,
  zoom,
  onZoomOut,
  onZoomReset,
  onZoomIn,
  onFit,
  onCentreRoot,
}: {
  network: Network;
  setDepth: (depth: number) => void;
  loading: boolean;
  counts: { companies: number; people: number };
  zoom: number;
  onZoomOut: () => void;
  onZoomReset: () => void;
  onZoomIn: () => void;
  onFit: () => void;
  onCentreRoot: () => void;
}) {
  const steps = depthSteps(network, loading);
  return (
    <div className="network-toolbar">
      <div className="network-depth" role="group" aria-label="Saistību dziļums">
        <button
          type="button"
          disabled={steps.lower === null}
          aria-label="Samazināt saistību dziļumu"
          title="Paslēpt ārējo saistību līmeni"
          onClick={() => steps.lower !== null && setDepth(steps.lower)}
        >
          −1
        </button>
        <span aria-live="polite">{network.depth}. līmenis</span>
        <button
          type="button"
          disabled={steps.higher === null}
          aria-label="Palielināt saistību dziļumu"
          title={expandDepthTitle(network)}
          onClick={() => steps.higher !== null && setDepth(steps.higher)}
        >
          +1
        </button>
      </div>
      <span className="network-count" role="status">
        {loading ? (
          <>
            <LoaderCircle size={13} className="spin" /> Ielādē…
          </>
        ) : (
          networkSummary(counts)
        )}
      </span>
      <div className="network-camera" role="group" aria-label="Grafika mērogs">
        <button
          type="button"
          aria-label="Attālināt"
          title="Attālināt"
          disabled={zoom <= MIN_ZOOM}
          onClick={onZoomOut}
        >
          <Minus size={15} />
        </button>
        <button
          type="button"
          className="network-scale"
          aria-label="Atjaunot 100% mērogu"
          onClick={onZoomReset}
        >
          {zoomPercent(zoom)}%
        </button>
        <button
          type="button"
          aria-label="Tuvināt"
          title="Tuvināt"
          disabled={zoom >= MAX_ZOOM}
          onClick={onZoomIn}
        >
          <Plus size={15} />
        </button>
        <button
          type="button"
          aria-label="Ietilpināt visu grafiku"
          title="Ietilpināt visu grafiku"
          onClick={onFit}
        >
          <Maximize2 size={15} />
        </button>
        <button
          type="button"
          aria-label="Centrēt sākuma uzņēmumu"
          title="Centrēt sākuma uzņēmumu"
          onClick={onCentreRoot}
        >
          <LocateFixed size={15} />
        </button>
      </div>
    </div>
  );
}
