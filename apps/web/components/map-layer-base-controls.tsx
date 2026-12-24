"use client";
import { useState } from "react";
import MapHoverSurface from "./map-hover-surface";
import { MapInfoItem } from "@shared/components/map-info";
import MapLayerIcon from "./map-layer-icon";
import styles from "@design/map-buildings-3d.module.css";
import {
  GEORIGA_PAGES,
  type BuildingModel,
  type Buildings3dStatus,
} from "@shared/lib/map-georiga-3d";
import { PHOTO_MAP } from "@shared/lib/map-imagery";
import type { RealityStatus } from "@shared/lib/map-reality";

type GeorigaModel = Exclude<BuildingModel, "auto">;

const REALITY_STATUS: Record<RealityStatus, string> = {
  off: "",
  zoom: "3D fotomodelis · tuvini karti",
  outside: "Šeit pieejamas vienkāršotas 3D ēkas",
  loading: "Ielādē 3D fotomodeli…",
  ready: "3D fotomodelis · GEO RĪGA",
  error: "3D fotomodelis nav pieejams — rāda vienkāršotas ēkas",
};
const MODEL_STATUS: Record<GeorigaModel, Record<Buildings3dStatus, string>> = {
  lod2: {
    off: "",
    zoom: "Ēkas 3D (LOD2) · tuvini karti",
    outside: "Ārpus Rīgas rāda vienkāršotas 3D ēkas",
    loading: "Ielādē GEO RĪGA LOD2 ēkas…",
    ready: "Ēkas 3D (LOD2) · GEO RĪGA · klikšķis uz ēkas rāda augstumu",
    error: "LOD2 ēkas nav pieejamas — rāda vienkāršotas ēkas",
    missing:
      "LOD2 ēku modelis šajā serverī vēl nav sagatavots — rāda vienkāršotas ēkas",
  },
  lod1: {
    off: "",
    zoom: "Ēkas 3D (LOD1) · tuvini karti",
    outside: "Ārpus Rīgas rāda vienkāršotas 3D ēkas",
    loading: "Ielādē GEO RĪGA LOD1 ēkas…",
    ready: "Ēkas 3D (LOD1) · GEO RĪGA · klikšķis uz ēkas rāda augstumu",
    error: "LOD1 ēkas nav pieejamas — rāda vienkāršotas ēkas",
    missing:
      "LOD1 ēku modelis šajā serverī vēl nav sagatavots — rāda vienkāršotas ēkas",
  },
};
const MODEL_INFO: Record<GeorigaModel, string> = {
  lod2: "Rīgas apkaimju LOD2 modeļi: ēku apjomi ar jumtu formām. Vēsturiskajam centram, tā aizsardzības zonai un 13 apbūves teritorijām no 2022. gada, pārējai pilsētai no LĢIA 2021. gada aerolāzerskenēšanas. Kartē ēkas novietotas uz plakanas zemes; augstumi un laukumi popupā aprēķināti no modeļa ģeometrijas. Tuvāk par mērogu ~1:20 000 parādās vienkāršoti bloki, pietuvinot — jumti.",
  lod1: "Rīgas LOD1 modelis: ēku kontūras ar plakanu jumtu maksimālajā augstumā (publicētais BLDGHEIGHT), no LĢIA 2021. gada aerolāzerskenēšanas. Vieglāks par LOD2; ēkas novietotas uz plakanas zemes.",
};

const modelChoices = (
  photo: boolean,
): { model: BuildingModel; label: string; hint: string }[] => [
  {
    model: "auto",
    label: photo ? "Fotomodelis" : "Vienkāršotas ēkas",
    hint: photo
      ? "GEO RĪGA realitātes modelis; citur vienkāršotas ēkas"
      : "OpenStreetMap kontūras visā kartē",
  },
  {
    model: "lod2",
    label: "Ēkas 3D (LOD2)",
    hint: "Jumtu formas · Rīga · GEO RĪGA",
  },
  {
    model: "lod1",
    label: "Ēkas 3D (LOD1)",
    hint: "Bloki ar augstumiem · Rīga · GEO RĪGA",
  },
];

function GeorigaCredit({ href }: { href: string }) {
  return (
    <>
      <a href={href} target="_blank" rel="noreferrer">
        GEO RĪGA · Rīgas valstspilsētas pašvaldība
      </a>
      <p>
        <a
          href="https://creativecommons.org/licenses/by/4.0/"
          target="_blank"
          rel="noreferrer"
        >
          CC BY 4.0
        </a>
      </p>
    </>
  );
}

/** Street or photo background. */
export function BaseMapSwitch({
  photo,
  onChange,
}: {
  photo: boolean;
  onChange: (photo: boolean) => void;
}) {
  const [pendingPhoto, setPendingPhoto] = useState<boolean | null>(null);
  const shownPhoto = pendingPhoto ?? photo;
  function choose(next: boolean) {
    setPendingPhoto(next);
    // Swapping the map style blocks the main thread for a moment; start the pill's
    // slide first so it is already running on the compositor when that happens.
    requestAnimationFrame(() =>
      requestAnimationFrame(() => {
        onChange(next);
        setPendingPhoto(null);
      }),
    );
  }
  return (
    <MapHoverSurface
      selectionKey={shownPhoto ? "photo" : "streets"}
      className="map-base-options"
      aria-label="Kartes fons"
    >
      <button aria-pressed={!shownPhoto} onClick={() => choose(false)}>
        <MapLayerIcon kind="streets" /> Ielu karte
      </button>
      <button aria-pressed={shownPhoto} onClick={() => choose(true)}>
        <MapLayerIcon kind="photo" /> Foto karte
      </button>
    </MapHoverSurface>
  );
}

export function BaseMapSource({ photo }: { photo: boolean }) {
  return (
    <MapInfoItem
      title={
        photo ? "Foto karte · avots un uzņemšanas laiks" : "Ielu karte · avots"
      }
      order={10}
    >
      <p>
        {photo ? PHOTO_MAP.description : "Ielas un vietvārdi · OpenStreetMap"}
      </p>
      <a
        href={
          photo
            ? PHOTO_MAP.sourceUrl
            : "https://www.openstreetmap.org/copyright"
        }
        target="_blank"
        rel="noreferrer"
      >
        Datu avots ↗
      </a>
    </MapInfoItem>
  );
}

/** State and source of the textured model drawn over the photo map. */
export function PhotoModelNote({ status }: { status: RealityStatus }) {
  return (
    <>
      <p className="map-reality-status" role="status">
        {REALITY_STATUS[status]}
      </p>
      <MapInfoItem title="3D fotomodelis · avots un detalizācija" order={11}>
        <p>
          GEO RĪGA realitātes modelis pieejamajās Rīgas teritorijās. Ģeometrija
          sagatavota kartes koordinātēs; attēli optimizēti ātrākai ielādei.
          Detalizācija mainās atbilstoši skatam.
        </p>
        <GeorigaCredit href="https://georiga.eu/atvertie-dati/lidar-punktu-makonis/" />
      </MapInfoItem>
    </>
  );
}

function GeorigaModelNote({
  model,
  status,
}: {
  model: GeorigaModel;
  status: Buildings3dStatus;
}) {
  return (
    <>
      <p className="map-reality-status" role="status">
        {MODEL_STATUS[model][status]}
      </p>
      <MapInfoItem
        title={`Ēkas 3D (${model.toUpperCase()}) · avots`}
        order={11}
      >
        <p>{MODEL_INFO[model]}</p>
        <GeorigaCredit href={GEORIGA_PAGES[model]} />
      </MapInfoItem>
    </>
  );
}

/** The 3D switch and, once on, which building model to draw. */
export function Buildings3dControl({
  on,
  photo,
  model,
  status,
  onChange,
  onModelChange,
}: {
  on: boolean;
  photo: boolean;
  model: BuildingModel;
  status: Buildings3dStatus;
  onChange: (on: boolean) => void;
  onModelChange: (model: BuildingModel) => void;
}) {
  return (
    <>
      <label>
        <input
          type="checkbox"
          checked={on}
          onChange={(event) => onChange(event.target.checked)}
        />
        <MapLayerIcon kind="buildings3d" />
        <span>{photo && model === "auto" ? "3D fotomodelis" : "3D ēkas"}</span>
      </label>
      {on && (
        <fieldset className={styles.models}>
          <legend>3D ēku modelis</legend>
          {modelChoices(photo).map((choice) => (
            <label key={choice.model}>
              <input
                type="radio"
                name="building-model"
                value={choice.model}
                checked={model === choice.model}
                onChange={() => onModelChange(choice.model)}
              />
              <span>
                {choice.label}
                <small>{choice.hint}</small>
              </span>
            </label>
          ))}
        </fieldset>
      )}
      {on && model !== "auto" && (
        <GeorigaModelNote model={model} status={status} />
      )}
    </>
  );
}
