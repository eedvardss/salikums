"use client";
import { MapInfoItem } from "./map-info";

import { Fragment } from "react";
import type { CadastralProfile } from "../lib/map-cadastral-profile";
import styles from "./map-property-values.module.css";

const euros = new Intl.NumberFormat("lv-LV", {
  style: "currency",
  currency: "EUR",
  maximumFractionDigits: 0,
});
export function propertyDate(value: string) {
  const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(value);
  return match ? `${match[3]}.${match[2]}.${match[1]}.` : value;
}
export default function MapCadastralValues({
  profile,
}: {
  profile: CadastralProfile;
}) {
  if (!profile.values.length) return null;
  const values = [...profile.values].sort((a, b) =>
    a.kind.localeCompare(b.kind),
  );
  return (
    <section className={styles.section} aria-label="Kadastrālā vērtība">
      <h2>Kadastrālā vērtība</h2>
      <dl className={styles.facts}>
        {values.map((value) => (
          <Fragment key={`${value.kind}:${value.date}`}>
            <dt>{value.kind === "fisc" ? "Fiskālā" : "Universālā"}</dt>
            <dd>{euros.format(value.amount)}</dd>
          </Fragment>
        ))}
      </dl>
      <MapInfoItem title="Kadastrālās vērtības · datumi un aprēķins" order={30}>
        <p>Kadastrālā vērtība nav tirgus cenas novērtējums.</p>
        {values.map((value) => (
          <p key={`${value.kind}:${value.date}`}>
            <strong>{value.kind === "fisc" ? "Fiskālā" : "Universālā"}</strong>{" "}
            · {propertyDate(value.date)}
            {value.description && (
              <>
                <br />
                {value.description}
              </>
            )}
          </p>
        ))}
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
