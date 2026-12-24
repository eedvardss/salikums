import type { ReactNode } from "react";
import { Car, Footprints, House, LandPlot } from "lucide-react";
import MapHoverSurface from "@/components/map-hover-surface";
import MapLayerIcon from "@/components/map-layer-icon";
import internet from "./map-internet-control.module.css";
import prices from "./map-prices.module.css";
import travel from "./map-travel-controls.module.css";

type SwitchProps<T extends string> = {
  /** What is being chosen, for screen readers. */
  label: string;
  options: { value: T; label: string }[];
  value: T;
  onChange: (value: T) => void;
};

/** A few choices side by side, one of them on; each switch of the map has its own look. */
function SwitchButtons<T extends string>({
  options,
  value,
  onChange,
  icons,
}: SwitchProps<T> & { icons?: Record<T, ReactNode> }) {
  return options.map((option) => (
    <button
      key={option.value}
      type="button"
      aria-pressed={option.value === value}
      onClick={() => onChange(option.value)}
    >
      {icons?.[option.value]}
      {icons ? <span>{option.label}</span> : option.label}
    </button>
  ));
}

/** A switch whose highlight slides to the chosen button. */
function SlidingSwitch<T extends string>({
  className,
  ...props
}: SwitchProps<T> & { className: string; icons?: Record<T, ReactNode> }) {
  return (
    <MapHoverSurface
      className={className}
      selectionKey={props.value}
      role="group"
      aria-label={props.label}
    >
      <SwitchButtons {...props} />
    </MapHoverSurface>
  );
}

function PlainSwitch<T extends string>({
  className,
  ...props
}: SwitchProps<T> & { className: string; icons?: Record<T, ReactNode> }) {
  return (
    <div className={className} role="group" aria-label={props.label}>
      <SwitchButtons {...props} />
    </div>
  );
}

const BACKGROUND_ICONS = {
  streets: <MapLayerIcon kind="streets" />,
  photo: <MapLayerIcon kind="photo" />,
};
const PROPERTY_ICONS = {
  parcel: <LandPlot size={17} />,
  building: <House size={17} />,
};
const TRAVEL_ICONS = {
  foot: <Footprints size={17} aria-hidden="true" />,
  car: <Car size={17} aria-hidden="true" />,
};

export const BackgroundSwitch = (props: SwitchProps<"streets" | "photo">) => (
  <SlidingSwitch
    {...props}
    className="map-base-options"
    icons={BACKGROUND_ICONS}
  />
);

export const PropertyPartSwitch = (
  props: SwitchProps<"parcel" | "building">,
) => (
  <SlidingSwitch
    {...props}
    className="map-property-switch"
    icons={PROPERTY_ICONS}
  />
);

export const NoisePeriodSwitch = <T extends string>(props: SwitchProps<T>) => (
  <SlidingSwitch {...props} className="map-noise-period" />
);

export const TravelModeSwitch = (props: SwitchProps<"foot" | "car">) => (
  <PlainSwitch {...props} className={travel.modes} icons={TRAVEL_ICONS} />
);

export const InternetSpeedSwitch = <T extends string>(
  props: SwitchProps<T>,
) => <PlainSwitch {...props} className={internet.focus} />;

export const PriceKindSwitch = <T extends string>(props: SwitchProps<T>) => (
  <PlainSwitch {...props} className={prices.tabs} />
);

export const HistorySideSwitch = <T extends string>(props: SwitchProps<T>) => (
  <PlainSwitch {...props} className="tm-sides" />
);
