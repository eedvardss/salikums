"use client";
import { MapInfoItem } from "./map-info";

import type { CadastralProfile } from "../lib/map-cadastral-profile";
import { propertyDate } from "./map-cadastral-values";
import styles from "./map-property-values.module.css";

const number = new Intl.NumberFormat("lv-LV", { maximumFractionDigits: 4 });
export default function MapCadastralEncumbrances({
  profile,
}: {
  profile: CadastralProfile;
}) {
  if (!profile.encumbrances?.length) return null;
  return (
    <section
      className={styles.section}
      aria-label="Kadastrā reģistrētie apgrūtinājumi"
    >
      <details className={styles.disclosure}>
        <summary className={styles.encumbranceTitle}>
          Reģistrētie apgrūtinājumi · {profile.encumbranceCount}
        </summary>
        <ul className={styles.encumbrances}>
          {profile.encumbrances.map((item, index) => (
            <li key={`${item.code}:${item.number}:${index}`}>
              <p>{item.name}</p>
              <small>
                {item.code}
                {item.area !== null && item.unit && (
                  <>
                    {" "}
                    ·{" "}
                    {number.format(
                      item.unit === "ha" ? item.area * 10000 : item.area,
                    )}{" "}
                    {item.unit === "ha" ? "m²" : item.unit}
                  </>
                )}
                {item.date && <> · {propertyDate(item.date)}</>}
              </small>
            </li>
          ))}
        </ul>
        {profile.encumbranceCount > profile.encumbrances.length && (
          <p>
            Parādīti {profile.encumbrances.length} no {profile.encumbranceCount}{" "}
            ierakstiem.
          </p>
        )}
      </details>
      <MapInfoItem title="Apgrūtinājumi · reģistra avots" order={15}>
        {" "}
        <p>
          Kadastra teksta ieraksti. Plānošanas kartes ierobežojumi ir atsevišķs
          avots.
        </p>
        <p>
          <a
            href="https://data.gov.lv/dati/dataset/kadastra-informacijas-sistemas-atvertie-dati"
            target="_blank"
            rel="noreferrer"
          >
            VZD · CC BY 4.0
          </a>
          {profile.sources[0]?.preparedAt && (
            <> · dati {propertyDate(profile.sources[0].preparedAt)}</>
          )}
        </p>
      </MapInfoItem>
    </section>
  );
}
