import {
  Box, LandPlot, Building2, Map, MapPinned, ScanLine, ClipboardList,
  ShieldAlert, Fence, TriangleAlert, Waves, Droplets, Snowflake,
  Volume2, Moon, TrainFront, Plane, FlaskConical, Flame, Factory, Route,
  Leaf, Mountain, TreeDeciduous, Trees, Construction, Hammer,
  Pickaxe, Building, Sprout, House, Image, Layers,
  type LucideIcon,
} from "lucide-react";

const icons: Record<string, LucideIcon> = {
  streets: Map, photo: Image, buildings3d: Box, parcels: LandPlot,
  buildings: Building2, zoning: MapPinned, restrictions: Fence,
  specialConditions: ClipboardList, riskZones: ShieldAlert,
  localPlans: Map, detailedPlans: ScanLine,
  floodSea: Waves, floodSpring: Droplets, floodIce: Snowflake,
  noiseRiga: Volume2, noiseRigaNight: Moon, noiseRail: TrainFront,
  noiseRailNight: TrainFront, noiseAirportNight: Plane,
  noiseRigaRoad: Route, noiseRigaRoadNight: Route,
  noiseRigaRail: TrainFront, noiseRigaRailNight: TrainFront,
  noiseRigaAirport: Plane, noiseRigaAirportNight: Plane,
  noiseRigaIndustry: Factory, noiseRigaIndustryNight: Factory,
  heatTariffs: Flame,
  noiseAirport: Plane, pollutionHistorical: FlaskConical,
  degradedBuildings: TriangleAlert, protectedAreas: Leaf,
  natureMonuments: Mountain, notableTrees: TreeDeciduous, forestStands: Trees,
  newBuildings: Construction, reconstruction: Hammer, demolition: Pickaxe,
  apartmentTransactions: Building, landTransactions: Sprout, houseTransactions: House,
};

/** Shared stroke, size and alignment; labels remain the accessible name. */
export default function MapLayerIcon({ kind }: { kind: string }) {
  const Icon = icons[kind] ?? Layers;
  return <Icon className="map-layer-icon" size={18} strokeWidth={1.65} aria-hidden="true" focusable="false" />;
}
