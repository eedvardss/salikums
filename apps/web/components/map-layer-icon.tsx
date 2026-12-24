import {
  Box,
  CloudSun,
  MountainSnow,
  Tractor,
  Wheat,
  WavesLadder,
  Bike,
  Gauge,
  Users,
  Wifi,
  LandPlot,
  Building2,
  Map,
  MapPinned,
  ScanLine,
  ClipboardList,
  ShieldAlert,
  Fence,
  TriangleAlert,
  Waves,
  Droplets,
  Snowflake,
  Volume2,
  Moon,
  TrainFront,
  Plane,
  FlaskConical,
  Flame,
  Factory,
  Route,
  Leaf,
  Mountain,
  TreeDeciduous,
  Trees,
  Construction,
  Hammer,
  Pickaxe,
  Building,
  Sprout,
  House,
  Image,
  Layers,
  Package,
  Landmark,
  Handshake,
  Siren,
  Recycle,
  Megaphone,
  Crosshair,
  Signpost,
  School,
  Thermometer,
  BadgeEuro,
  Lightbulb,
  Milestone,
  Spline,
  BrickWall,
  Castle,
  Grid2x2,
  MapPin,
  Heater,
  PanelTop,
  type LucideIcon,
} from "lucide-react";
import {
  MAP_MARKER_ICONS,
  hasMapMarkerIcon,
} from "@shared/lib/map-marker-icons";

const icons: Record<string, LucideIcon> = {
  cycling: Bike,
  buildingEnergy: Gauge,
  populationDensity: Users,
  internetCoverage: Wifi,
  internetFixed: Wifi,
  internetMobile: Wifi,
  streets: Map,
  photo: Image,
  buildings3d: Box,
  parcels: LandPlot,
  buildings: Building2,
  zoning: MapPinned,
  restrictions: Fence,
  specialConditions: ClipboardList,
  riskZones: ShieldAlert,
  localPlans: Map,
  detailedPlans: ScanLine,
  floodSea: Waves,
  floodSpring: Droplets,
  floodIce: Snowflake,
  noiseRiga: Volume2,
  noiseRigaNight: Moon,
  noiseRail: TrainFront,
  noiseRailNight: TrainFront,
  noiseAirportNight: Plane,
  noiseRigaRoad: Route,
  noiseRigaRoadNight: Route,
  noiseRigaRail: TrainFront,
  noiseRigaRailNight: TrainFront,
  noiseRigaAirport: Plane,
  noiseRigaAirportNight: Plane,
  noiseRigaIndustry: Factory,
  noiseRigaIndustryNight: Factory,
  heatTariffs: Flame,
  waterArrears: Droplets,
  parcelLockers: Package,
  melioration: WavesLadder,
  fieldBlocks: Tractor,
  declaredFields: Wheat,
  reliefLatvia: MountainSnow,
  noiseAirport: Plane,
  pollutionHistorical: FlaskConical,
  degradedBuildings: TriangleAlert,
  protectedAreas: Leaf,
  natureMonuments: Mountain,
  notableTrees: TreeDeciduous,
  forestStands: Trees,
  newBuildings: Construction,
  reconstruction: Hammer,
  demolition: Pickaxe,
  apartmentTransactions: Building,
  landTransactions: Sprout,
  houseTransactions: House,
  rigaNeighbourhoods: Grid2x2,
  rigaDistricts: Map,
  rigaStreets: Signpost,
  rigaRedLines: Spline,
  rigaZoningFloors: Building,
  rigaPlanAreas: BrickWall,
  rigaHistoricUse: Castle,
  rigaHistoricRules: Castle,
  rigaMunicipalLand: Landmark,
  rigaMunicipalBuildings: Landmark,
  rigaMunicipalDeals: Handshake,
  rigaFunctionLand: LandPlot,
  rigaFunctionBuildings: Building2,
  rigaEducationGrounds: School,
  rigaInvestment: BadgeEuro,
  rigaPublicSpaceProjects: Construction,
  rigaSmartCity: Lightbulb,
  rigaPosters: PanelTop,
  rigaAdSites: Megaphone,
  rigaStopShelters: Megaphone,
  rigaGeodetic: Crosshair,
  rigaStreetWorks: Hammer,
  rigaScooters: Milestone,
  rigaPolice: Siren,
  rigaEvacuation: MapPin,
  rigaTrees: TreeDeciduous,
  rigaWaste: Recycle,
  rigaNoise2021Day: Volume2,
  rigaHeatingEfficiency: Thermometer,
  rigaRenovated: Gauge,
  rigaHeatZones: Heater,
  rigaStructures: Building2,
  rigaDemolished: Pickaxe,
};

/** Shared stroke, size and alignment; labels remain the accessible name. */
export default function MapLayerIcon({ kind }: { kind: string }) {
  if (hasMapMarkerIcon(kind)) {
    return (
      <svg
        className="map-layer-icon"
        width={18}
        height={18}
        viewBox="0 0 24 24"
        fill="none"
        strokeLinecap="round"
        strokeLinejoin="round"
        aria-hidden="true"
        focusable="false"
      >
        {MAP_MARKER_ICONS[kind].paths.map((path, index) => (
          <path
            key={index}
            d={path.d}
            fill={path.fill}
            stroke={path.stroke}
            strokeWidth={path.strokeWidth}
          />
        ))}
      </svg>
    );
  }
  const Icon = icons[kind] ?? Layers;
  return (
    <Icon
      className="map-layer-icon"
      size={18}
      strokeWidth={1.65}
      aria-hidden="true"
      focusable="false"
    />
  );
}
