import Switch, { type SwitchOption } from "@/components/switch";

/** Every choice on the map looks like the site's other switches. */
export {
  default as HistorySideSwitch,
  default as InternetSpeedSwitch,
  default as NoisePeriodSwitch,
  default as PriceKindSwitch,
  default as PropertyPartSwitch,
  default as TravelModeSwitch,
} from "@/components/switch";

type Background = "streets" | "photo";

/** Leads the layer list, so it keeps the list's margins. */
export function BackgroundSwitch(props: {
  label: string;
  options: SwitchOption<Background>[];
  value: Background;
  onChange: (value: Background) => void;
}) {
  return (
    <div className="map-layer-body">
      <Switch {...props} />
    </div>
  );
}
