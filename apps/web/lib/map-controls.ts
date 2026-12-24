import * as maplibregl from "maplibre-gl";

/** Exit the page's fullscreen (native or MapLibre's CSS fallback). */
export async function exitMapFullscreen(
  map: maplibregl.Map,
  root: HTMLElement,
) {
  if (document.fullscreenElement === root)
    await document.exitFullscreen().catch(() => {});
  if (root.classList.contains("maplibregl-pseudo-fullscreen"))
    // Use the control's own action so its title, events and map resize stay in sync.
    map
      .getContainer()
      .querySelector<HTMLButtonElement>(".maplibregl-ctrl-shrink")
      ?.click();
}

/**
 * Keep the source credits behind their info button: with dozens of layers they cover the map.
 * MapLibre opens a compact panel once, when the map is created, and then leaves it to the reader.
 */
function collapseCredits(map: maplibregl.Map) {
  const credits = map.getContainer().querySelector(".maplibregl-ctrl-attrib");
  credits?.classList.remove("maplibregl-compact-show");
  credits?.removeAttribute("open");
}

/** OpenStreetMap's licence asks for a credit that is visible without opening anything. */
class OpenStreetMapCredit implements maplibregl.IControl {
  private link = document.createElement("a");

  onAdd() {
    this.link.className = "maplibregl-ctrl map-osm-credit";
    this.link.href = "https://www.openstreetmap.org/copyright";
    this.link.target = "_blank";
    this.link.rel = "noreferrer";
    this.link.textContent = "© OpenStreetMap";
    return this.link;
  }

  onRemove() {
    this.link.remove();
  }
}

/**
 * Map controls, with fullscreen covering the whole page rather than the canvas.
 * The page's header offset follows fullscreen in `useMapHeaderOffset`.
 */
export function installMapControls(map: maplibregl.Map, root: HTMLElement) {
  map.addControl(
    new maplibregl.NavigationControl({ showCompass: true }),
    "bottom-right",
  );
  map.addControl(
    new maplibregl.FullscreenControl({ container: root }),
    "bottom-right",
  );
  const exitOnEscape = (event: KeyboardEvent) => {
    const fallback =
      root.classList.contains("maplibregl-pseudo-fullscreen") &&
      !!map.getContainer().querySelector(".maplibregl-ctrl-shrink");
    if (
      event.key !== "Escape" ||
      (document.fullscreenElement !== root && !fallback)
    )
      return;
    event.preventDefault();
    void exitMapFullscreen(map, root);
  };
  document.addEventListener("keydown", exitOnEscape);
  map.addControl(
    new maplibregl.ScaleControl({ unit: "metric" }),
    "bottom-left",
  );
  map.addControl(new OpenStreetMapCredit(), "bottom-left");
  collapseCredits(map);
  return () => document.removeEventListener("keydown", exitOnEscape);
}
