"use client";
import { MapInfoItem } from "./map-info";
import {
  AREA_LABELS,
  SUB_AREAS,
  TAX_REASONS,
  floorLabel,
  ownerLabel,
  personLabel,
  premisesLabel,
  wearLabel,
  type CadastralDetails,
  type useCadastralDetails,
} from "@/lib/map-cadastral-details";
import { formatDate } from "@/lib/map-format";
import base from "./map-property-values.module.css";
import styles from "./map-cadastral-details.module.css";

const SOURCE =
  "https://data.gov.lv/dati/dataset/kadastra-informacijas-sistemas-atvertie-dati";
const number = new Intl.NumberFormat("lv-LV", { maximumFractionDigits: 1 });
const euros = new Intl.NumberFormat("lv-LV", {
  style: "currency",
  currency: "EUR",
  maximumFractionDigits: 0,
});
const OPEN_GROUPS = 8;

function Source({ details }: { details: CadastralDetails }) {
  const date = details.sources.find((s) => s.preparedAt)?.preparedAt;
  return (
    <p>
      <a href={SOURCE} target="_blank" rel="noreferrer">
        VZD kadastra atvērtie dati · CC BY 4.0
      </a>
      {date && <> · dati {formatDate(date)}</>}
    </p>
  );
}

/** Building profile, premises groups, owner types and marks (VZD KIS open data). */
export default function MapCadastralDetails({
  state,
}: {
  state: ReturnType<typeof useCadastralDetails>;
}) {
  if (state.loading)
    return (
      <p className="map-caption" role="status">
        Ielādē ēkas un īpašuma datus…
      </p>
    );
  if (state.error)
    return (
      <p className="map-caption">
        {state.error}{" "}
        <button type="button" className="map-source-link" onClick={state.retry}>
          Mēģināt vēlreiz
        </button>
      </p>
    );
  const details = state.data;
  if (!details) return null;
  return (
    <>
      {details.building && <Building details={details} />}
      {details.premiseGroups.length > 0 && <PremiseGroups details={details} />}
      {details.ownership && <Ownership details={details} />}
      {details.marks.length > 0 && <Marks details={details} />}
      {details.unavailable.length > 0 && (
        <p className="map-caption">
          Daļa ēkas un īpašuma datu šobrīd nav pieejama.{" "}
          <button
            type="button"
            className="map-source-link"
            onClick={state.retry}
          >
            Mēģināt vēlreiz
          </button>
        </p>
      )}
    </>
  );
}

function Building({ details }: { details: CadastralDetails }) {
  const b = details.building!;
  const wear = wearLabel(b);
  const areas = AREA_LABELS.filter(([key]) => b.areas?.[key] != null);
  return (
    <section className={base.section} aria-label="Ēkas raksturojums">
      <h2>Ēkas raksturojums</h2>
      {b.unauthorised && (
        <p className={styles.flag}>
          Kadastrā ēkas nosaukumā norādīta patvaļīga būvniecība.
        </p>
      )}
      {b.notForLandBook && (
        <p className={styles.flag}>
          Kadastrā atzīmēts: dati nav izmantojami ierakstīšanai zemesgrāmatā.
        </p>
      )}
      <dl className={styles.rows}>
        {wear && (
          <div className={styles.wide}>
            <dt>Nolietojums{b.wearDate && ` · ${formatDate(b.wearDate)}`}</dt>
            <dd>{wear}</dd>
          </div>
        )}
        {b.kindName && (
          <div className={styles.wide}>
            <dt>Būves tips</dt>
            <dd>{b.kindName}</dd>
          </div>
        )}
        {b.volumeM3 != null && (
          <div>
            <dt>Būvtilpums</dt>
            <dd>{number.format(b.volumeM3)} m³</dd>
          </div>
        )}
        {b.premiseGroupCount != null && (
          <div>
            <dt>Telpu grupas</dt>
            <dd>{b.premiseGroupCount}</dd>
          </div>
        )}
        {areas.map(([key, label]) => (
          <div
            key={key}
            className={SUB_AREAS.has(key) ? styles.sub : undefined}
          >
            <dt>{label}</dt>
            <dd>{number.format(b.areas![key]!)} m²</dd>
          </div>
        ))}
      </dl>
      {b.elements && b.elements.length > 0 && (
        <ul className={styles.list} aria-label="Konstruktīvie elementi">
          {b.elements.map((element) => (
            <li key={element.name}>
              <span>{element.name}</span>
              <span className={styles.amount}>{element.year ?? ""}</span>
              <small>{element.materials.join("; ")}</small>
            </li>
          ))}
        </ul>
      )}
      {b.improvements && b.improvements.length > 0 && (
        <details className={base.disclosure}>
          <summary>Labiekārtojumi · {b.improvements.length}</summary>
          <ul className={styles.list}>
            {b.improvements.map((item) => (
              <li key={item}>
                <span>{item}</span>
              </li>
            ))}
          </ul>
        </details>
      )}
      <MapInfoItem title="Ēkas raksturojums · kadastra dati" order={25}>
        <p>
          Nolietojuma grupas V1–V5 un procentu robežas: Kadastrālās vērtēšanas
          noteikumu (MK 18.02.2020. Nr. 103) 6. pielikums. Nolietojumu nosaka
          kadastrālajā uzmērīšanā vai apsekošanā; tas var neatspoguļot vēlākus
          remontus.
        </p>
        <p>
          Īpašniekiem avotā ir tikai tiesību statuss un personas veids (fiziska,
          juridiska, valsts, pašvaldība). Vārdi, kodi un kopīpašnieku daļas
          netiek publicēti un netiek rādīti.
        </p>
        <Source details={details} />
      </MapInfoItem>
    </section>
  );
}

function PremiseGroups({ details }: { details: CadastralDetails }) {
  const groups = details.premiseGroups;
  return (
    <section className={base.section} aria-label="Telpu grupas">
      <details className={base.disclosure} open={groups.length <= OPEN_GROUPS}>
        <summary className={base.encumbranceTitle}>
          Telpu grupas · {groups.length}
          {details.premiseGroupsLimited && "+"}
        </summary>
        <ul className={styles.list}>
          {groups.map((group) => (
            <li key={group.reference}>
              <span>
                {[
                  group.name,
                  floorLabel(group.floor),
                  group.premises != null && premisesLabel(group.premises),
                ]
                  .filter(Boolean)
                  .join(" · ")}
              </span>
              <span className={styles.amount}>
                {group.areaM2 != null && `${number.format(group.areaM2)} m²`}
              </span>
              <small>
                {group.reference}
                {group.use && ` · ${group.use}`}
              </small>
            </li>
          ))}
        </ul>
      </details>
    </section>
  );
}

function Ownership({ details }: { details: CadastralDetails }) {
  const o = details.ownership!;
  if (!o.properties.length && !o.flats.length && !o.building.length)
    return null;
  return (
    <section className={base.section} aria-label="Īpašuma tiesības">
      <h2>Īpašuma tiesības</h2>
      <dl className={styles.rows}>
        {o.properties.map((p) => (
          <div key={p.reference} className={styles.wide}>
            <dt>
              {p.kind} · {p.reference}
              {p.division && ` · ${p.division}`}
            </dt>
            {p.owners.length > 0 && <dd>{ownerLabel(p.owners)}</dd>}
          </div>
        ))}
        {o.flats.map((group) => (
          <div key={group.kind} className={styles.wide}>
            <dt>
              {group.kind === "Dzīvokļa īpašums"
                ? "Dzīvokļa īpašumi"
                : group.kind}{" "}
              · {group.count}
            </dt>
            <dd>
              {[
                ...Object.entries(group.persons).map(
                  ([person, count]) => `${personLabel(person, count)} ${count}`,
                ),
                group.mixed > 0 && `ar dažādu veidu īpašniekiem ${group.mixed}`,
                group.unknown > 0 && `bez ziņām ${group.unknown}`,
              ]
                .filter(Boolean)
                .join(" · ")}
            </dd>
          </div>
        ))}
        {o.building.length > 0 && (
          <div className={styles.wide}>
            <dt>Būve</dt>
            <dd>{ownerLabel(o.building)}</dd>
          </div>
        )}
      </dl>
      <p className={styles.note}>Avotā ir tikai personas veids, bez vārdiem.</p>
    </section>
  );
}

function Marks({ details }: { details: CadastralDetails }) {
  return (
    <section className={base.section} aria-label="Kadastra atzīmes">
      <h2>Kadastra atzīmes · {details.marks.length}</h2>
      <ul className={styles.list}>
        {details.marks.map((mark, index) => (
          <li key={`${mark.label}:${index}`}>
            <span>{mark.label}</span>
            <span className={styles.amount}>{formatDate(mark.date)}</span>
            {mark.scope === "property" && <small>Nekustamajam īpašumam</small>}
          </li>
        ))}
      </ul>
    </section>
  );
}

function money(value: number) {
  return euros.format(value);
}

const OPEN_OBJECTS = 4;
function ValueRows({
  objects,
}: {
  objects: NonNullable<CadastralDetails["composition"]>["objects"];
}) {
  return (
    <dl className={`${styles.rows} ${styles.objects}`}>
      {objects.map((o) => (
        <div key={o.reference}>
          <dt>
            {o.type === "parcel" ? "Zeme" : o.use || "Būve"} · {o.reference}
          </dt>
          <dd>{o.value != null ? money(o.value) : "nav"}</dd>
        </div>
      ))}
    </dl>
  );
}

/** Land + buildings = cadastral value, and an NĪN estimate at state base rates. */
export function MapCadastralTax({
  details,
}: {
  details: CadastralDetails | undefined;
}) {
  const c = details?.composition;
  const tax = details?.tax;
  if (!details || !c || !tax || tax.reason === "no-property") return null;
  const owners = tax.owners ?? [];
  const only = owners.length === 1 ? owners[0] : "";
  const natural = tax.natural;
  // Land and non-residential buildings use one rate for everyone: show one line.
  const same =
    natural != null &&
    natural.min === natural.max &&
    natural.min === tax.merchant;
  return (
    <section className={base.section} aria-label="Vērtības sastāvs un nodoklis">
      {c.objects.length > 1 && (
        <>
          <h2>Vērtības sastāvs · fiskālā</h2>
          {c.objects.length > OPEN_OBJECTS ? (
            <details className={base.disclosure}>
              <summary>Zeme un būves · {c.objects.length}</summary>
              <ValueRows objects={c.objects} />
            </details>
          ) : (
            <ValueRows objects={c.objects} />
          )}
          <dl className={styles.rows}>
            {c.total != null && (
              <div className={styles.total}>
                <dt>Kopā{c.property && ` · īpašums ${c.property}`}</dt>
                <dd>{money(c.total)}</dd>
              </div>
            )}
          </dl>
        </>
      )}
      <h2 className={c.objects.length > 1 ? styles.spaced : undefined}>
        Nekustamā īpašuma nodoklis · aplēse
      </h2>
      {tax.merchant != null ? (
        <dl className={styles.rows}>
          {same ? (
            <div
              className={
                only === "fiziska persona" || only === "juridiska persona"
                  ? styles.owner
                  : undefined
              }
            >
              <dt>Fiziska persona un komersants</dt>
              <dd>{money(tax.merchant)} gadā</dd>
            </div>
          ) : (
            <>
              <div
                className={
                  only === "fiziska persona" ? styles.owner : undefined
                }
              >
                <dt>Fiziska persona</dt>
                <dd>
                  {natural
                    ? natural.min === natural.max
                      ? `${money(natural.min)} gadā`
                      : `${money(natural.min)}–${money(natural.max)} gadā`
                    : "nav aprēķināts"}
                </dd>
              </div>
              <div
                className={
                  only === "juridiska persona" ? styles.owner : undefined
                }
              >
                <dt>Komersants</dt>
                <dd>{money(tax.merchant)} gadā</dd>
              </div>
            </>
          )}
        </dl>
      ) : null}
      {tax.reason && TAX_REASONS[tax.reason] && (
        <p className={styles.note}>{TAX_REASONS[tax.reason]}</p>
      )}
      {tax.merchant != null && (
        <p className={styles.note}>
          Aplēse pēc likuma pamatlikmēm no pašreizējās fiskālās vērtības, nav
          nodokļu konsultācija. Pašvaldības
          {details.municipality && ` (${details.municipality})`} likmes un
          atvieglojumi var atšķirties —{" "}
          {tax.rules ? (
            <a href={tax.rules} target="_blank" rel="noreferrer">
              skatīt saistošos noteikumus
            </a>
          ) : (
            "skatīt tās saistošos noteikumus"
          )}
          .
          {owners.some((p) => p === "valsts" || p === "pašvaldība") &&
            " Valsts un pašvaldību īpašumiem var būt atbrīvojumi."}
        </p>
      )}
      <MapInfoItem title="Nodokļa aplēse · likums un pieņēmumi" order={30}>
        <p>
          Likums{" "}
          <a href={tax.law} target="_blank" rel="noreferrer">
            “Par nekustamā īpašuma nodokli”
          </a>{" "}
          3. pants, ja pašvaldība nav noteikusi savas likmes: zemei un
          nedzīvojamām ēkām 1,5 %; mājoklim, ko neizmanto saimnieciskai
          darbībai, 0,2 % līdz 56 915 €, 0,4 % daļai līdz 106 715 € un 0,6 %
          virs tās. Komersanta mājoklim 1,5 %, ja tas nav izīrēts dzīvošanai ar
          zemesgrāmatā nostiprinātu īri (1.⁷ un 1.⁸ daļa).
        </p>
        <p>
          Ja īpašumā ir vairākas dzīvojamās ēkas vai citas ēkas, kas var būt
          palīgēkas (1.² daļa), rādīts diapazons starp iespējamām likmju
          piemērošanām. Nodokli aprēķina no vērtības taksācijas gada 1. janvārī;
          minimālais maksājums 7 € pašvaldībā.
        </p>
        <p>
          Nav ņemti vērā: pašvaldību likmes un atvieglojumi, likmes mājoklim bez
          deklarētām personām, papildlikme neapstrādātai lauksaimniecības zemei,
          3 % likme vidi degradējošām būvēm, lauku zemes speciālā vērtība.
        </p>
        <Source details={details} />
      </MapInfoItem>
    </section>
  );
}
