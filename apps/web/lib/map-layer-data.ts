import type { CommunityMetadata } from "./map-community";
import type { MobilityMetadata } from "./map-mobility";
import type { ParcelMetadata } from "./map-parcel-lockers";
import type { VectorLayer } from "./map-vector-overlays";

/** Which overlays are switched on, by layer kind. */
export type Overlays = Partial<Record<string, boolean>>;

/** What the loaded map sources report about themselves, by layer kind. */
export type LayerData = {
  status: Record<string, string>;
  communityMetadata: Record<string, CommunityMetadata>;
  mobilityMetadata: Record<string, MobilityMetadata>;
  parcelMetadata?: ParcelMetadata;
  vectorOverlays: Set<string>;
  vectorMetadata: Record<string, VectorLayer>;
  /** Every local vector manifest has answered (available or not). */
  vectorChecked?: boolean;
};
