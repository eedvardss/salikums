import { MAP_MARKER_ICONS, hasMapMarkerIcon } from "../lib/map-marker-icons";

/** The marker a layer draws on the map, beside its name; nothing for other layers. */
export default function MapMarkerIcon({
  kind,
  className,
}: {
  kind: string;
  className?: string;
}) {
  if (!hasMapMarkerIcon(kind)) return null;
  return (
    <svg
      className={className}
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
