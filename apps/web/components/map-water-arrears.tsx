"use client";
import { useEffect, useState } from "react";
import {
  asOfLabel,
  FIXTURE_LABEL,
  waterArrearsLabel,
  waterArrearsSummary,
  type WaterArrearsMetadata,
} from "@/lib/map-water-arrears";

const METADATA_URL = "/api/v1/map/utilities/water-arrears";
let pending: Promise<WaterArrearsMetadata> | null = null;

function loadMetadata() {
  pending ??= fetch(METADATA_URL)
    .then(async (response) => {
      if (!response.ok) throw new Error("Water arrears metadata unavailable");
      return (await response.json()) as WaterArrearsMetadata;
    })
    .catch((error) => {
      pending = null; // A later mount may try again.
      throw error;
    });
  return pending;
}

/** The active report's date, counts and test-data flag; undefined while loading or unreachable. */
export function useWaterArrearsMetadata() {
  const [metadata, setMetadata] = useState<WaterArrearsMetadata>();
  useEffect(() => {
    let active = true;
    loadMetadata()
      .then((value) => active && setMetadata(value))
      .catch(() => {});
    return () => {
      active = false;
    };
  }, []);
  return metadata;
}

export function MapWaterArrearsName() {
  return <>{waterArrearsLabel(useWaterArrearsMetadata())}</>;
}

function FixtureNotice() {
  return (
    <p className="map-caption" role="note">
      <strong>{FIXTURE_LABEL}</strong> — sintētiski izstrādes dati, nevis Rīgas
      ūdens pārskats.
    </p>
  );
}

/** Marker meaning, what an empty spot means, and how many addresses were left out. */
export function MapWaterArrearsLegend() {
  const metadata = useWaterArrearsMetadata();
  return (
    <div className="map-water-arrears-legend">
      {metadata?.available && metadata.fixture && <FixtureNotice />}
      {metadata?.available && (
        <ul aria-label="Apzīmējumi">
          <li>
            <i aria-hidden="true" />
            Ēka pārskatā · summa popupā
          </li>
          <li>Nav punkta — nezināms, nevis 0 €</li>
        </ul>
      )}
      <p className="map-caption">{waterArrearsSummary(metadata)}</p>
    </div>
  );
}

/** Provenance for the info panel: report date, import, counts and the report link. */
export function MapWaterArrearsSource() {
  const metadata = useWaterArrearsMetadata();
  if (!metadata?.available) return null;
  const s = metadata.statistics;
  return (
    <>
      {metadata.fixture && <FixtureNotice />}
      <p>
        Stāvoklis uz {asOfLabel(metadata.asOf)} (datums no paša pārskata).
        Pārskatā {s.parsed_buildings} Rīgas ēkas; kartē {s.matched_exact}{" "}
        piesaistītas pēc precīzas adreses un {s.matched_key} pēc ēkas adreses
        bez pasta indeksa. Nav rādītas: {s.ambiguous} neviennozīmīgas,{" "}
        {s.unmatched} adrešu reģistrā neatrastas un{" "}
        {s.excluded_duplicate_buildings} pārskatā atkārtotas ēkas.
      </p>
      <a href={metadata.sourceUrl} target="_blank" rel="noreferrer">
        SIA “Rīgas ūdens” · publicētais pārskats ↗
      </a>
      <p>Ēku punkti: VZD adrešu reģistrs, CC BY 4.0.</p>
    </>
  );
}
