/** What the list of projects covers and what its amounts mean. */
export default function ProjectsDataText({
  unlinkedAvailable,
}: {
  /** Organisations without a company-register link are imported too. */
  unlinkedAvailable?: boolean;
}) {
  return (
    <>
      <p>
        Kas tiek īstenots, kas to dara un kā izlietots ES finansējums. CFLA
        projektu kopija aptver ES fondus 2014–2020, 2021–2027 un Atveseļošanas
        fondu.{" "}
        {unlinkedAvailable
          ? "Šeit redzami projekti ar vismaz vienu saņēmēju, partneri vai izpildītāju, ko avots identificē ar organizācijas reģistrācijas numuru. Uzņēmumi sasaistīti ar mūsu uzņēmumu reģistra kopiju tikai pēc šī numura; iestādes un citas organizācijas bez UR ieraksta parādītas kā publicētas, bez uzņēmuma profila saites."
          : "Šeit redzami projekti ar vismaz vienu mūsu uzņēmumu reģistra kopijā identificētu saņēmēju, partneri vai izpildītāju."}
      </p>
      <p>
        Piešķirtais ES līdzfinansējums, projekta kopējās izmaksas un maksājumi
        ir atšķirīgi rādītāji. Datu un avotu datumi pieejami katrā projektā.
      </p>
      <p>
        Šis ir piešķirtā finansējuma katalogs; tas neuzrāda atvērtus
        pieteikšanās konkursus.
      </p>
    </>
  );
}
