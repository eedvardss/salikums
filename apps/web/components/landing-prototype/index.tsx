"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import {
  ArrowLeft,
  ArrowRight,
  Maximize,
  Minimize,
  Menu,
  ChevronUp,
  X,
} from "lucide-react";
import MapView from "../map-view";
import Editorial from "./editorial";
import Focus from "./focus";
import Territory from "./territory";
import Light from "./light";
import Register from "./register";
import Night from "./night";
import Amber from "./amber";
import Linen from "./linen";
import Pine from "./pine";
import White from "./white";
import Black from "./black";
import Glass from "./glass";
import "./apple-kit.css";
import MapPreview from "./map-preview";
import PrototypeSearch from "./search";
import type { DesignVariant } from "./types";
import "./landing-prototype.css";
import "./focus-family.css";

const variants = [
  { key: "editorial", name: "Redakcija", Component: Editorial },
  { key: "focus", name: "Fokuss 02", Component: Focus },
  { key: "territory", name: "Teritorija", Component: Territory },
  { key: "focus-light", name: "Gaisma", Component: Light },
  { key: "focus-register", name: "Reģistrs", Component: Register },
  { key: "focus-night", name: "Nakts", Component: Night },
  { key: "focus-amber", name: "Dzintars", Component: Amber },
  { key: "focus-linen", name: "Lino", Component: Linen },
  { key: "focus-pine", name: "Priede", Component: Pine },
  { key: "focus-white", name: "Balts", Component: White },
  { key: "focus-black", name: "Melns", Component: Black },
  { key: "focus-glass", name: "Stikls", Component: Glass },
] as const;
// The latest round is shown first; earlier studies stay reachable.
const latest = ["focus-white", "focus-black", "focus-glass"];

/** Local, read-only design comparison. The unchanged homepage remains at `/`. */
export default function LandingPrototype({
  fixed,
}: { fixed?: DesignVariant } = {}) {
  const params = useSearchParams();
  const router = useRouter();
  const root = useRef<HTMLDivElement>(null);
  const index = Math.max(
    0,
    variants.findIndex((v) => v.key === (fixed ?? params.get("variant"))),
  );
  const { key: variant, Component } = variants[index];
  const isMap = !fixed && params.get("view") === "map";
  const focusFamily = variant === "focus" || variant.startsWith("focus-");
  const [menu, setMenu] = useState(false);
  const [designControls, setDesignControls] = useState(false);
  const [earlier, setEarlier] = useState<boolean | null>(null);
  const showEarlier = earlier ?? !latest.includes(variant);
  const [fullscreen, setFullscreen] = useState(false);
  const [canFullscreen, setCanFullscreen] = useState(false);
  const homeParams = new URLSearchParams(params);
  homeParams.delete("view");
  const homeHref = `/?${homeParams}`;
  const mapParams = new URLSearchParams(params);
  mapParams.set("view", "map");
  if (!mapParams.has("lat")) {
    for (const [key, value] of Object.entries({
      lat: "56.95600",
      lng: "24.10800",
      z: "14",
      parcels: "1",
      buildings: "1",
      "3d": "0",
    }))
      mapParams.set(key, value);
  }
  const mapHref = fixed ? "/map" : `/?${mapParams}`;

  const choose = useCallback(
    (next: DesignVariant) => {
      const url = new URL(window.location.href);
      url.searchParams.set("variant", next);
      router.replace(url.pathname + url.search, { scroll: false });
    },
    [router],
  );

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null;
      if (
        event.altKey ||
        event.ctrlKey ||
        event.metaKey ||
        event.shiftKey ||
        target?.closest(
          "input, textarea, select, button, a, [contenteditable], canvas, [role='region']",
        )
      )
        return;
      if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
      event.preventDefault();
      choose(
        variants[
          (index + (event.key === "ArrowRight" ? 1 : variants.length - 1)) %
            variants.length
        ].key,
      );
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [choose, index]);

  useEffect(() => {
    setCanFullscreen(document.fullscreenEnabled);
    const sync = () => setFullscreen(!!document.fullscreenElement);
    document.addEventListener("fullscreenchange", sync);
    return () => document.removeEventListener("fullscreenchange", sync);
  }, []);

  useEffect(() => {
    setMenu(false);
  }, [isMap, variant]);

  useEffect(() => {
    if (!menu) return;
    const outside = (event: PointerEvent) => {
      if (
        event.target instanceof Element &&
        !event.target.closest(".lp-navigation, .lp-menu-button")
      )
        setMenu(false);
    };
    const escape = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      setMenu(false);
      root.current
        ?.querySelector<HTMLButtonElement>(".lp-menu-button")
        ?.focus({ preventScroll: true });
    };
    document.addEventListener("pointerdown", outside);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("pointerdown", outside);
      document.removeEventListener("keydown", escape);
    };
  }, [menu]);

  const header = (
    <header
      className="lp-header"
      data-compact={(variant === "focus" && !isMap) || undefined}
    >
      <Link
        href={homeHref}
        className="lp-brand"
        aria-label="Salikums sākumlapa"
      >
        <img src="/brand/salikums.svg" alt="" width={29} height={29} />
        Salikums
      </Link>
      {focusFamily && !isMap && (
        <Link className="lp-header-map" href={mapHref}>
          Karte <ArrowRight size={16} aria-hidden="true" />
        </Link>
      )}
      <button
        className="lp-menu-button"
        aria-label={menu ? "Aizvērt izvēlni" : "Atvērt izvēlni"}
        aria-expanded={menu}
        aria-controls="lp-navigation"
        onClick={() => setMenu(!menu)}
        onKeyDown={(event) => {
          if (event.key === "Escape") setMenu(false);
        }}
      >
        {menu ? <X size={19} /> : <Menu size={19} />}
        <span>Izvēlne</span>
      </button>
      <nav
        id="lp-navigation"
        className="lp-navigation"
        data-open={menu}
        aria-label="Galvenā navigācija"
        onKeyDown={(event) => {
          if (event.key === "Escape") setMenu(false);
        }}
      >
        <Link href="/companies">Uzņēmumi</Link>
        <Link
          href={mapHref}
          data-map=""
          aria-current={isMap ? "page" : undefined}
        >
          Karte
        </Link>
        <Link href="/funding">Publiskā nauda</Link>
        <Link href="/procurement">Iepirkumi</Link>
      </nav>
      {isMap && canFullscreen && (
        <button
          className="lp-fullscreen"
          aria-label={fullscreen ? "Samazināt karti" : "Karte pilnekrānā"}
          onClick={async () => {
            try {
              if (document.fullscreenElement) await document.exitFullscreen();
              else await root.current?.requestFullscreen();
            } catch {
              setCanFullscreen(false);
            }
          }}
        >
          {fullscreen ? <Minimize size={17} /> : <Maximize size={17} />}
          <span>{fullscreen ? "Samazināt" : "Pilnekrāns"}</span>
        </button>
      )}
    </header>
  );
  const footer = (
    <footer className="lp-footer">
      <span>Salikums</span>
      <nav aria-label="Vietnes informācija">
        <Link href="/sources">Datu avoti</Link>
        <Link href="/privacy">Privātums</Link>
        <Link href="/terms">Noteikumi</Link>
        <Link href="/data-corrections">Labot datus</Link>
      </nav>
    </footer>
  );

  return (
    <div
      ref={root}
      className="landing-design-prototype"
      data-variant={variant}
      data-view={isMap ? "map" : "landing"}
    >
      {isMap ? (
        <div className="lp-map-design">
          {header}
          <div className="lp-map-host">
            <MapView key={variant} previewVariant={variant} />
          </div>
        </div>
      ) : (
        <Component
          header={header}
          search={<PrototypeSearch />}
          map={<MapPreview />}
          footer={footer}
          mapHref={mapHref}
          hasQuery={!!params.get("q")}
        />
      )}
      {!fixed && !designControls && (
        <button
          className="lp-preview-toggle"
          aria-label="Atvērt dizainu salīdzinājumu"
          onClick={() => setDesignControls(true)}
        >
          Dizaini <span>{variants[index].name}</span>
          <ChevronUp size={14} aria-hidden="true" />
        </button>
      )}
      {!fixed && designControls && (
        <aside
          className="lp-design-switcher"
          aria-label="Dizaina priekšskatījumi"
        >
          <span className="lp-design-label">Dizaini</span>
          <button
            className="lp-previous"
            aria-label="Iepriekšējais dizains"
            onClick={() =>
              choose(
                variants[(index + variants.length - 1) % variants.length].key,
              )
            }
          >
            <ArrowLeft size={16} />
          </button>
          <div className="lp-variants">
            {variants
              .filter((item) => latest.includes(item.key) !== showEarlier)
              .map((item, i) => (
                <button
                  key={item.key}
                  aria-pressed={variant === item.key}
                  onClick={() => choose(item.key)}
                >
                  <span>{i + 1}</span> {item.name}
                </button>
              ))}
          </div>
          <button
            className="lp-earlier"
            aria-label={
              showEarlier
                ? "Rādīt jaunākos dizainus"
                : "Rādīt iepriekšējos dizainus"
            }
            onClick={() => setEarlier(!showEarlier)}
          >
            {showEarlier ? "Jaunākie" : "Iepriekšējie"}
          </button>
          <button
            className="lp-next"
            aria-label="Nākamais dizains"
            onClick={() => choose(variants[(index + 1) % variants.length].key)}
          >
            <ArrowRight size={16} />
          </button>
          <div className="lp-views">
            <Link href={homeHref} aria-current={!isMap ? "page" : undefined}>
              Sākums
            </Link>
            <Link href={mapHref} aria-current={isMap ? "page" : undefined}>
              Karte
            </Link>
          </div>
          <button
            aria-label="Aizvērt dizainu salīdzinājumu"
            onClick={() => setDesignControls(false)}
          >
            <X size={15} />
          </button>
        </aside>
      )}
    </div>
  );
}
