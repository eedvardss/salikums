"use client";
import { useEffect, type RefObject } from "react";

/** Height assumed for the site header until it can be measured. */
const DEFAULT_HEADER_HEIGHT = 64;

const FULLSCREEN_EVENTS = ["fullscreenchange", "webkitfullscreenchange"];

/**
 * The map page fills the viewport below the site header (all of it in
 * fullscreen): keeps `--map-header` on the page in step with the header. This
 * is its only writer; it follows the header's size, native fullscreen and the
 * map control's pseudo-fullscreen class.
 */
export function useMapHeaderOffset(root: RefObject<HTMLElement | null>) {
  useEffect(() => {
    const page = root.current;
    if (!page) return;
    const header = document.querySelector<HTMLElement>(".site-header");
    const update = () => {
      const fullscreen =
        document.fullscreenElement === page ||
        (document as { webkitFullscreenElement?: Element | null })
          .webkitFullscreenElement === page ||
        page.classList.contains("maplibregl-pseudo-fullscreen");
      page.style.setProperty(
        "--map-header",
        `${
          fullscreen
            ? 0
            : (header?.getBoundingClientRect().height ?? DEFAULT_HEADER_HEIGHT)
        }px`,
      );
    };
    update();
    const resize = new ResizeObserver(update);
    if (header) resize.observe(header);
    const pseudo = new MutationObserver(update);
    pseudo.observe(page, { attributes: true, attributeFilter: ["class"] });
    for (const name of FULLSCREEN_EVENTS)
      document.addEventListener(name, update);
    return () => {
      resize.disconnect();
      pseudo.disconnect();
      for (const name of FULLSCREEN_EVENTS)
        document.removeEventListener(name, update);
    };
  }, [root]);
}
