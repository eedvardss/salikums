"use client";
import { Coins } from "lucide-react";
import { MapInfoItem } from "./map-info";
import { formatDate } from "@shared/lib/map-format";
import {
  TAX_REASONS,
  type CadastralDetails,
} from "@shared/lib/map-cadastral-details";
import type { CadastralProfile } from "@shared/lib/map-cadastral-profile";
import {
  Disclosure,
  PropertySection,
  Rows,
  SourceLine,
  Stats,
  ui,
} from "./map-property-ui";

const SOURCE =
  "https://data.gov.lv/dati/dataset/kadastra-informacijas-sistemas-atvertie-dati";
const euros = new Intl.NumberFormat("lv-LV", {
  style: "currency",
  currency: "EUR",
  maximumFractionDigits: 0,
});
const KIND = { fisc: "Fiskālā", univ: "Universālā" } as const;
const whole = new Intl.NumberFormat("lv-LV", { maximumFractionDigits: 0 });

/** Compact tax lines: one number when everyone pays the same, two otherwise. */
function taxLines(tax: NonNullable<CadastralDetails["tax"]>) {
  if (tax.merchant == null) return [];
  const natural = tax.natural;
  if (
    natural != null &&
    natural.min === natural.max &&
    natural.min === tax.merchant
  )
    return [{ who: "", amount: euros.format(tax.merchant) }];
  const person = natural
    ? natural.min === natural.max
      ? `${euros.format(natural.min)}`
      : `${euros.format(natural.min)}–${euros.format(natural.max)}`
    : "nav aprēķināts";
  return [
    { who: "fiziskai personai", amount: person },
    { who: "komersantam", amount: euros.format(tax.merchant) },
  ];
}

/**
 * "Vērtība": the fiscal and universal cadastral value of the selected object, the other
 * objects of its property when there are any (never repeating the selected one), and the
 * tax estimate in a line or two. Disclaimers and the law live in "Avoti un aprēķini".
 */
export default function MapPropertyValue({
  profile,
  details,
  reference,
  onRetry,
}: {
  profile: CadastralProfile | undefined;
  details: CadastralDetails | undefined;
  reference: string;
  onRetry: () => void;
}) {
  const values = [...(profile?.values ?? [])].sort((a, b) =>
    a.kind.localeCompare(b.kind),
  );
  const composition = details?.composition;
  const tax =
    details?.tax && details.tax.reason !== "no-property" ? details.tax : null;
  const others =
    composition && composition.objects.length > 1
      ? composition.objects.filter((object) => object.reference !== reference)
      : [];
  const lines = tax ? taxLines(tax) : [];
  const reason = tax?.reason ? TAX_REASONS[tax.reason] : "";
  // VZD's valuation file can be briefly unreachable; say so rather than show nothing.
  const missing =
    !values.length && Boolean(profile?.unavailable.includes("valuation"));
  if (!values.length && !others.length && !lines.length && !reason && !missing)
    return null;
  const preparedAt = profile?.sources.find((s) => s.preparedAt)?.preparedAt;
  return (
    <PropertySection title="Kadastrālā vērtība" icon={Coins}>
      {missing && (
        <p className={ui.status}>
          Vērtības dati pašlaik nav pieejami.{" "}
          <button type="button" className={ui.more} onClick={onRetry}>
            Mēģināt vēlreiz
          </button>
        </p>
      )}
      <Stats
        items={values.map((value) => ({
          label: KIND[value.kind],
          value: whole.format(value.amount),
          unit: "€",
        }))}
      />
      {others.length > 0 && composition && (
        <>
          <Rows
            rows={[
              {
                label: "Visa īpašuma fiskālā vērtība",
                value:
                  composition.total != null
                    ? euros.format(composition.total)
                    : "nav",
              },
            ]}
          />
          <Disclosure
            lead={false}
            quiet
            title={`Īpašuma sastāvs · ${others.length} ${
              others.length === 1 ? "cits objekts" : "citi objekti"
            }`}
          >
            <Rows
              rows={others.map((object) => ({
                label: (
                  <>
                    {object.type === "parcel" ? "Zeme" : object.use || "Būve"}
                    <small>{object.reference}</small>
                  </>
                ),
                value:
                  object.value != null ? euros.format(object.value) : "nav",
              }))}
            />
            {composition.property && (
              <p>
                Nekustamā īpašuma kadastra Nr. {composition.property}
                {composition.propertyKind && ` · ${composition.propertyKind}`}
                {composition.divided && ` · ${composition.divided}`}.
              </p>
            )}
          </Disclosure>
        </>
      )}
      {lines.length > 0 && (
        <Rows
          rows={lines.map((line) => ({
            label: (
              <>
                Nekustamā īpašuma nodoklis gadā
                <small>
                  aplēse
                  {line.who
                    ? ` ${line.who}`
                    : " fiziskai personai un komersantam"}
                </small>
              </>
            ),
            value: line.amount,
          }))}
        />
      )}
      {reason && <p className={ui.note}>{reason}</p>}
      <MapInfoItem
        title="Vērtība · kadastrālā vērtība un nodokļa aplēse"
        order={12}
        anchor="value"
      >
        <p>Kadastrālā vērtība nav tirgus cenas novērtējums.</p>
        {values.map((value) => (
          <p key={`${value.kind}:${value.date}`}>
            <strong>{KIND[value.kind]}</strong> · {formatDate(value.date)}
            {value.description && (
              <>
                <br />
                {value.description}
              </>
            )}
          </p>
        ))}
        {tax && tax.merchant != null && (
          <>
            <p>
              Aplēse pēc likuma pamatlikmēm no pašreizējās fiskālās vērtības,
              nav nodokļu konsultācija. Pašvaldības
              {details?.municipality && ` (${details.municipality})`} likmes un
              atvieglojumi var atšķirties —{" "}
              {tax.rules ? (
                <a href={tax.rules} target="_blank" rel="noreferrer">
                  skatīt saistošos noteikumus
                </a>
              ) : (
                "skatīt tās saistošos noteikumus"
              )}
              .
              {tax.owners?.some((p) => p === "valsts" || p === "pašvaldība") &&
                " Valsts un pašvaldību īpašumiem var būt atbrīvojumi."}
            </p>
            <p>
              Likums{" "}
              <a href={tax.law} target="_blank" rel="noreferrer">
                “Par nekustamā īpašuma nodokli”
              </a>{" "}
              3. pants, ja pašvaldība nav noteikusi savas likmes: zemei un
              nedzīvojamām ēkām 1,5 %; mājoklim, ko neizmanto saimnieciskai
              darbībai, 0,2 % līdz 56 915 €, 0,4 % daļai līdz 106 715 € un 0,6 %
              virs tās. Komersanta mājoklim 1,5 %, ja tas nav izīrēts dzīvošanai
              ar zemesgrāmatā nostiprinātu īri (1.⁷ un 1.⁸ daļa).
            </p>
            <p>
              Ja īpašumā ir vairākas dzīvojamās ēkas vai citas ēkas, kas var būt
              palīgēkas (1.² daļa), rādīts diapazons starp iespējamām likmju
              piemērošanām. Nodokli aprēķina no vērtības taksācijas gada 1.
              janvārī; minimālais maksājums 7 € pašvaldībā.
            </p>
            <p>
              Nav ņemti vērā: pašvaldību likmes un atvieglojumi, likmes mājoklim
              bez deklarētām personām, papildlikme neapstrādātai
              lauksaimniecības zemei, 3 % likme vidi degradējošām būvēm, lauku
              zemes speciālā vērtība.
            </p>
          </>
        )}
        <SourceLine
          name="VZD · kadastra atvērtie dati"
          url={SOURCE}
          licence="CC BY 4.0"
          dataDate={preparedAt ? formatDate(preparedAt) : undefined}
        />
      </MapInfoItem>
    </PropertySection>
  );
}
