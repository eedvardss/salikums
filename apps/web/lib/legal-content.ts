export type LegalDocumentKey = "privacy" | "terms" | "cookies" | "corrections";

export type LegalSection = {
  id: string;
  title: string;
  paragraphs: string[];
  links?: { label: string; href: string }[];
};

export type LegalDocument = {
  title: string;
  description: string;
  updatedAt: string;
  sections: LegalSection[];
};

const updatedAt = "2026-09-30";
/** Privacy, cookies and terms changed with browser lists and the 9 Oct 2026 legal audit. */
const browserStorageUpdatedAt = "2026-10-09";
const previewIdentity =
  "Šī ir vietnes izstrādes versija. Pirms publiskas palaišanas šeit jānorāda pakalpojuma sniedzēja un personas datu pārziņa identitāte, adrese un saziņas informācija.";
const previewContact =
  "Šajā izstrādes versijā saziņas adrese vēl nav konfigurēta. Publiskā pakalpojumā pirms palaišanas jābūt pieejamam strādājošam saziņas kanālam.";

/** Copy for the current public-data product. This is not a legal launch approval. */
const legalDocuments: Record<LegalDocumentKey, LegalDocument> = {
  privacy: {
    title: "Privātuma politika",
    description:
      "Kādus personas datus izmanto Salikums, kāpēc tos izmanto un kā īstenot savas tiesības.",
    updatedAt: browserStorageUpdatedAt,
    sections: [
      {
        id: "operator",
        title: "Pārzinis un saziņa",
        paragraphs: [previewIdentity],
      },
      {
        id: "scope",
        title: "Uz ko attiecas šī politika",
        paragraphs: [
          "Politika attiecas gan uz vietnes apmeklētājiem, gan uz fiziskām personām, kuru profesionālās vai uzņēmējdarbības lomas norādītas mūsu izmantotajos avotos. Salikums ir neatkarīgs informācijas pakalpojums; tas nav valsts reģistrs.",
          "Uzņēmuma dati var ietvert arī personas datus, piemēram, amatpersonas vārdu vai juridisko adresi, kas vienlaikus ir cilvēka dzīvesvieta. Tas, ka informācija ir publiski pieejama, neatceļ personas datu aizsardzību.",
        ],
      },
      {
        id: "records",
        title: "Informācija no publiskiem avotiem",
        paragraphs: [
          "Uzņēmumu profilos izmantojam Uzņēmumu reģistra un citu attiecīgajā sadaļā norādīto avotu ziņas: uzņēmuma rekvizītus, finanšu pārskatus, amatpersonu un īpašnieku lomas, lomu datumus, publisku finansējumu un iepirkumus. Adreses pārbaudei izmantojam Valsts zemes dienesta adreses kodam atbilstošo ierakstu; vienā oficiālajā adresē reģistrēti uzņēmumi tiek parādīti pēc šī adreses koda. Vienāda adrese nepierāda kopīgu īpašnieku, īpašuma tiesības vai faktisko darbības vietu. Profesionālo reģistru ziņas drīkst publiskot tikai pēc attiecīgā avota izmantošanas un personas datu apstrādes pamata pārbaudes.",
          "Personu lomu sasaistīšanai var izmantot avotā pieejamus daļēji aizklātus identifikatorus un citus salīdzināšanas datus. Šie pierādījumi ir nodalīti no publiski attēlotās informācijas. Personas kodi, aizklātie kodi, dzimšanas dati un privātā kontaktinformācija netiek iekļauti publiskajos profilos.",
          "Sasaistījums nav oficiāls identitātes apliecinājums. Atsevišķi līdzīga vārda ieraksti nav automātiski apvienojami. Avota saite un datu iegūšanas laiks palīdz pārbaudīt informācijas izcelsmi; iegūšanas laiks nav garantija, ka avots tajā pašā brīdī atjaunināts.",
          "Uzņēmuma profilā var būt norādīta uzņēmuma tīmekļa vietne, tās ikona un saziņas tālrunis. Iespējamās vietnes atrodam pēc uzņēmuma nosaukuma un Common Crawl publiskajā tīmekļa arhīvā; vietni pieņemam tikai tad, ja tajā publicēts šī uzņēmuma nosaukums un reģistrācijas numurs. Lapas lejupielādē mūsu serveris, ievērojot vietnes robots.txt norādes. Tālruni rādām tikai tad, ja uzņēmums to pats publicējis savā vietnē kā saziņas tālruni. Ja tas ir jūsu personīgais tālrunis vai vietne nav šī uzņēmuma, ziņojiet par to, un ierakstu izvērtēsim un, ja pamatoti, izņemsim.",
        ],
      },
      {
        id: "purposes",
        title: "Nolūki un tiesiskais pamats",
        paragraphs: [
          "Uzņēmējdarbības lomu un adreses datu apstrādes nolūks ir pārskatāma informācija par uzņēmumiem un darījumu partneru saistībām. Šādai apstrādei izvērtējam VDAR 6. panta 1. punkta f) apakšpunktā paredzētās leģitīmās intereses: informācijas pārbaudāmību, uzņēmējdarbības caurskatāmību un kļūdainu sasaistījumu novēršanu. Publiskošanu drīkst sākt tikai pēc nepieciešamības un interešu līdzsvara izvērtējuma; atvērtu datu licence pati par sevi šo izvērtējumu neaizstāj.",
          "Tehnisko datu izmantošanas nolūks ir pieprasītā satura nodrošināšana, darbības kļūdu novēršana un pakalpojuma drošība. Saziņas pieprasījuma dati nepieciešami, lai izskatītu iesniegumu un atbildētu. Datu subjektu tiesību pieprasījumu izskatīšana nepieciešama arī VDAR pienākumu izpildei.",
          "Šajā versijā nav reklāmas profilēšanas, lietotāju kontu vai maksas abonementu. Ja šādi pakalpojumi tiks pievienoti, to datu apstrādes nolūki, pamati un nosacījumi jāizskaidro pirms izmantošanas.",
        ],
      },
      {
        id: "visitors",
        title: "Apmeklētāju un saziņas dati",
        paragraphs: [
          "Lai atbildētu uz pieprasījumu, serveris apstrādā savienojuma un pieprasījuma datus. Tehniskos žurnālos var būt IP adrese, pieprasītā adrese, pieprasījuma laiks un atbildes kods. Meklēšanas teksts var būt daļa no pieprasījuma adreses. Neievadiet meklētājā privātus identifikatorus vai sensitīvu informāciju.",
          "Nesen skatīto uzņēmumu sarakstu veido un glabā tikai jūsu pārlūks šajā ierīcē. Tas netiek nosūtīts mūsu serverim, nav sasaistīts ar kontu un netiek sinhronizēts starp ierīcēm. Personu profilu apmeklējumi sarakstā netiek ierakstīti. Sarakstu var notīrīt vai izslēgt; sīkāk tas aprakstīts sīkdatņu lapā.",
          "Arī jūsu saglabātos uzņēmumu sarakstus un piezīmes glabā tikai jūsu pārlūks šajā ierīcē; tie netiek nosūtīti mūsu serverim un nav sasaistīti ar kontu. Lai parādītu sarakstu ar pašreizējiem datiem, serveris saņem tikai tajā iekļauto uzņēmumu reģistrācijas numurus, tāpat kā citu pieprasījumu gadījumā. Sarakstus var dzēst sīkdatņu lapā.",
          "Sazinoties ar mums, jūs sniedzat atbildes adresi, pieprasījuma saturu un paša pievienotos materiālus. Sūtiet tikai konkrētā jautājuma izskatīšanai vajadzīgo informāciju; personas apliecinoša dokumenta kopija nav parasta prasība kļūdas paziņošanai.",
        ],
        links: [{ label: "Sīkdatnes un pārlūka glabātuve", href: "/cookies" }],
      },
      {
        id: "recipients",
        title: "Kam informācija ir pieejama",
        paragraphs: [
          "Publiskajā profilā parādītā informācija ir pieejama vietnes apmeklētājiem. Publiskie API un eksporta kanāli var izplatīt tikai tiem paredzētos laukus. Privāti sasaistīšanas pierādījumi nav publiska eksporta daļa.",
          "Pirms publiskas palaišanas pārzinim jānorāda faktiskie mitināšanas un saziņas pakalpojumu sniedzēji, glabāšanas vietas un, ja piemērojams, datu nosūtīšana ārpus Eiropas Ekonomikas zonas un tās aizsardzības pasākumi. Šīs izstrādes versijas dokumenti neapliecina vēl neizvēlēta pakalpojumu sniedzēja praksi.",
          "Adreses meklēšanu un pārbaudi VZD adrešu reģistrā veic serveris pēc ievadītā teksta vai oficiālā adreses koda. Sadaļā Karte kartes fonu (OpenFreeMap dati), kadastra, plānojuma un vides slāņu attēlus un apzīmējumus, informāciju par kartē izvēlēto punktu, ortofoto, 3D modeli un vēsturiskās kartes (LĢIA, LNB) pārlūkam piegādā mūsu serveris — no savas kopijas vai, ja nepieciešams, pieprasot tos oficiālajam avotam; šie avoti saņem servera, nevis lietotāja IP adresi, kā arī pieprasīto kartes apgabalu vai izvēlētā punkta koordinātas. Uzņēmuma nosaukumu un reģistrācijas numuru kartes pakalpojumiem nenosūtām. Ierīces atrašanās vieta netiek pieprasīta. Kartes skatījums un izvēlētās adreses vai uzņēmuma identifikators tiek saglabāts lapas URL; kopīgojot saiti, šo informāciju redz tās saņēmējs.",
        ],
      },
      {
        id: "retention",
        title: "Glabāšana un aktualizācija",
        paragraphs: [
          "Aktuālie un vēsturiskie reģistra dati jānodala. Vēsturiskas lomas nedrīkst attēlot kā pašreizējas. Avota labojums, aizklāšana vai pieejamības ierobežojums jāizvērtē arī mūsu profilos, sasaistījumos un saglabātajās kopijās; veca kopija pati par sevi nedod tiesības informāciju publiskot bez termiņa.",
          "Pirms publiskas palaišanas pārzinim jāapstiprina un jāpublicē konkrēti glabāšanas termiņi vai pamatoti kritēriji reģistra kopijām, sasaistīšanas pierādījumiem, tehniskajiem žurnāliem, saziņai un rezerves kopijām. Šajā vietējā izstrādes versijā publiskā pakalpojuma glabāšanas grafiks vēl nav apstiprināts.",
        ],
      },
      {
        id: "automation",
        title: "Automātiski aprēķini un sasaistījumi",
        paragraphs: [
          "Finanšu kopsavilkumus un salīdzinājumus veidojam pēc pārbaudāmām aprēķinu formulām un datiem. Avota vērtējums, piemēram, VID reitings, jānošķir no mūsu aprēķina. Šīs versijas finanšu teksti netiek ģenerēti ar ārēju mākslīgā intelekta pakalpojumu.",
          "Vietne pati nepieņem lēmumus par aizdevuma, darba, apdrošināšanas vai citas tiesības piešķiršanu personai. Automātiska datu apvienošana var kļūdīties; par nepareizu sasaistījumu var ziņot atsevišķi no kļūdas valsts reģistrā.",
        ],
      },
      {
        id: "rights",
        title: "Jūsu tiesības",
        paragraphs: [
          "Atbilstoši piemērojamajiem nosacījumiem jums ir tiesības saņemt informāciju un piekļuvi saviem personas datiem, lūgt labošanu, dzēšanu vai apstrādes ierobežošanu. Tiesības uz datu pārnesamību attiecas uz noteiktiem automatizētas apstrādes gadījumiem, kas balstīti piekrišanā vai līgumā.",
          "Ja apstrāde balstīta leģitīmajās interesēs, varat iebilst, norādot savas konkrētās situācijas apstākļus. Publisks avots nav pamats automātiski noraidīt iebildumu vai dzēšanas pieprasījumu. Pieprasījumu izvērtē individuāli un sniedz pamatojumu.",
          "Uz tiesību pieprasījumu jāatbild bez nepamatotas kavēšanās, parasti viena mēneša laikā. Ja likumā atļautajos gadījumos nepieciešams pagarinājums, par to un iemeslu jāinformē sākotnējā viena mēneša termiņā. Identitātes pārbaudei drīkst prasīt tikai samērīgi nepieciešamo informāciju.",
          "Jums ir tiesības iesniegt sūdzību Datu valsts inspekcijā vai citā kompetentā uzraudzības iestādē un izmantot tiesas aizsardzību.",
        ],
        links: [
          {
            label: "Ziņot par datu kļūdu vai izmantot savas tiesības",
            href: "/data-corrections",
          },
          {
            label: "Datu valsts inspekcija",
            href: "https://www.dvi.gov.lv/lv/datu-subjekta-tiesibas",
          },
        ],
      },
    ],
  },
  terms: {
    title: "Lietošanas noteikumi",
    description:
      "Pakalpojuma saturs, datu izmantošana un informācijas ierobežojumi.",
    updatedAt: browserStorageUpdatedAt,
    sections: [
      {
        id: "operator",
        title: "Pakalpojuma sniedzējs",
        paragraphs: [previewIdentity],
      },
      {
        id: "service",
        title: "Informācijas pakalpojums",
        paragraphs: [
          "Salikums apkopo un attēlo pārbaudāmu informāciju no attiecīgajās sadaļās norādītiem avotiem. Satura apskate šajā versijā ir bez maksas. Vietne nav valsts reģistrs un neizsniedz oficiālas izziņas.",
          "Katram datu avotam ir savs tvērums un atjaunošanas laiks. Neatrasts ieraksts nenozīmē, ka fakts nepastāv. Trūkstoša skaitliska vērtība nav nulle. Būtiskus darījumu, juridiskus un īpašuma lēmumus pārbaudiet attiecīgajā oficiālajā avotā.",
        ],
      },
      {
        id: "comparisons",
        title: "Salīdzinājumi, saistības un vērtējumi",
        paragraphs: [
          "Nozares salīdzinājums ir uzņēmumu atlase pēc norādītās metodikas. Vienāds NACE kods pats par sevi nepierāda, ka uzņēmumi konkurē konkrētā produktu tirgū. Finanšu rādītāji jāsalīdzina, ievērojot pārskata periodu, valūtu un individuālā vai konsolidētā pārskata veidu.",
          "Saistību grafiks parāda avotos norādītas lomas un mūsu izskaidrotus sasaistījumus. Saistība pati par sevi nenorāda uz pārkāpumu. Personas sasaistījums nav valsts apstiprināta identitāte. Avota reitings jāvērtē tā noteiktajā tvērumā un datumā.",
          "Piešķirts finansējums vai līguma summa nav automātiski faktiskais maksājums. Kadastrālā vērtība nav tirgus cena; uzņēmuma juridiskā adrese nav pierādījums īpašuma tiesībām. Ja attēlota karte, tās precizitāte un slāņu datumi jāvērtē atbilstoši norādītajam avotam.",
          "Aplēses un pazīmes, piemēram, vidējās bruto algas aplēse no VID publicētajām samaksātajām sociālajām iemaksām, ir mūsu aprēķins pēc norādītās metodes. Tās nav valsts iestādes vai uzņēmuma apliecināti dati, kredītspējas vērtējums vai pārkāpuma konstatējums. Atzīme par ierakstu kādā reģistrā norāda tikai uz šo ierakstu tā publicēšanas datumā; iespējama vārda sakritība nav identitātes apstiprinājums.",
        ],
      },
      {
        id: "reuse",
        title: "Datu atkārtota izmantošana",
        paragraphs: [
          "Pamatdatu atkārtotu izmantošanu regulē attiecīgā avota licence un normatīvie akti. Mēs nepieprasām ekskluzīvas tiesības uz valsts publicētiem faktiem. Attiecinājumu prasošiem datiem saglabājiet norādi uz avotu, licences saiti un informāciju par izmaiņām.",
          "Kartes fons un no OpenStreetMap iegūtie slāņi ir © OpenStreetMap līdzautori, pieejami ar Open Database License (ODbL); no tiem atvasinātas datubāzes jāizplata ar to pašu licenci. Datiem, kuriem avots nenorāda atvērtu licenci (piemēram, pakomātu atrašanās vietām), lejupielāde netiek piedāvāta.",
          "Vietnes programmatūrai, noformējumam, pievienotajiem tekstiem, fontiem un trešo pušu attēliem var būt atsevišķas tiesības. Atvērtu datu licence nenozīmē, ka visa vietne vai jebkura trešās puses datubāze ir brīvi pārkopējama.",
          "Atkārtoti izmantojot personas datus, saņēmējam patstāvīgi jāievēro personas datu aizsardzības prasības. Šie noteikumi nedod atļauju mēģināt atjaunot aizklātus identifikatorus, vajāt personas, veidot prettiesiskus profilus vai apiet piekļuves ierobežojumus.",
        ],
      },
      {
        id: "access",
        title: "Godprātīga piekļuve",
        paragraphs: [
          "Neveiciet darbības, kas apdraud pakalpojuma drošību vai pieejamību. Automatizētai piekļuvei jāievēro publicētās API robežas un avotu nosacījumi. Tehniskus piekļuves ierobežojumus nedrīkst apiet.",
          "Pakalpojuma sniedzējs var samērīgi ierobežot piekļuvi, ja tas nepieciešams konkrēta drošības riska vai ļaunprātīgas izmantošanas novēršanai. Datu kļūdas vai privātuma pieprasījuma iesniegšana pati par sevi nav ļaunprātīga izmantošana.",
        ],
      },
      {
        id: "corrections",
        title: "Kļūdas un izmaiņas",
        paragraphs: [
          "Avota kļūda un kļūda mūsu aprēķinā vai sasaistījumā ir atšķirīgi jautājumi. Par abiem var ziņot; mūsu kļūdas izvērtējam paši. Avota datu labošanai var būt vajadzīga arī vēršanās pie attiecīgā datu turētāja.",
          "Satura pārklājums un pieejamība var mainīties, tostarp avota labojumu vai piekļuves ierobežojumu dēļ. Dokumentu atjauninājuma datums ir norādīts šajā lapā. Maksas pakalpojumiem, ja tie tiks ieviesti, pirms pasūtījuma būs jānorāda atsevišķi cenas, norēķinu, atteikuma un atcelšanas nosacījumi.",
        ],
        links: [
          {
            label: "Datu labošana un privātuma pieprasījumi",
            href: "/data-corrections",
          },
        ],
      },
      {
        id: "law",
        title: "Atbildība un piemērojamās tiesības",
        paragraphs: [
          "Informācijas izmantošana neatceļ pienākumu pārbaudīt darījumam būtiskos faktus. Šie noteikumi neizslēdz atbildību vai tiesības, ko obligāti paredz likums, un neierobežo datu subjektu vai patērētāju tiesību aizsardzību.",
          "Pakalpojumam piemērojamas Latvijas un attiecīgās Eiropas Savienības tiesības, ievērojot obligāti piemērojamās patērētāju aizsardzības normas. Neskaidrību vai strīdu vispirms var pieteikt pakalpojuma sniedzējam; tas neliedz vērsties kompetentā iestādē vai tiesā.",
        ],
      },
    ],
  },
  cookies: {
    title: "Sīkdatnes un pārlūka glabātuve",
    description:
      "Kā vietne izmanto pārlūku un kādi izsekošanas rīki ir iespējoti.",
    updatedAt: browserStorageUpdatedAt,
    sections: [
      {
        id: "current",
        title: "Pašreizējā versija",
        paragraphs: [
          "Pašreizējā lietotnē nav ieviestas reklāmas vai analītikas sīkdatnes, izsekošanas pikseļi vai apmeklētāju profilēšanas pakalpojumi. Pārlūka localStorage lietotne izmanto tikai nesen skatīto uzņēmumu sarakstam un izvēlei to neglabāt, kā arī jūsu pašu saglabātajiem uzņēmumu sarakstiem un piezīmēm (sīkāk zemāk). Ja agrākā versijā šajā pārlūkā izvēlēts klasiskais noformējums, lapa nolasa šo atzīmi (atlas-theme), lai to parādītu; jaunas noformējuma izvēles netiek saglabātas. sessionStorage netiek izmantota. Tā kā izsekošanas rīku nav, nav arī izvēles loga piekrišanai neobligātai izsekošanai.",
          "Meklēšanas filtri var būt norādīti lapas adresē. Sadaļu, grafiku un izvēļņu stāvoklis tiek uzturēts atvērtās lapas darbībai. Pārlūka parastā satura kešatmiņa un pārlūkošanas vēsture nav reklāmas sīkdatnes.",
          "Servera tehniskie pieprasījumu dati ir atsevišķa datu apstrāde. Informācija par to ir privātuma politikā.",
        ],
        links: [{ label: "Privātuma politika", href: "/privacy" }],
      },
      {
        id: "recent-companies",
        title: "Nesen skatītie uzņēmumi",
        paragraphs: [
          "Atverot uzņēmuma profilu, pārlūks savā localStorage saglabā uzņēmuma reģistrācijas numuru, nosaukumu un apskates laiku, ne vairāk kā 10 pēdējiem uzņēmumiem. Sarakstu redzat sākumlapā un ātrās meklēšanas logā. Personu profilu apmeklējumi netiek ierakstīti.",
          "Saraksts netiek nosūtīts mūsu serverim, netiek izmantots analītikai vai reklāmai un nav pieejams citās ierīcēs. Tas glabājas, līdz to notīrāt, izslēdzat vai pārlūkā dzēšat šīs vietnes datus; privātās pārlūkošanas logā pārlūks to parasti dzēš, aizverot logu. Izslēdzot vēsturi, saraksts tiek dzēsts, jauni ieraksti netiek veidoti un localStorage paliek tikai atzīme par šo izvēli.",
        ],
      },
      {
        id: "saved-lists",
        title: "Saglabātie uzņēmumi",
        paragraphs: [
          "Ja saglabājat uzņēmumu sarakstā (uzņēmuma profilā, uzņēmumu atlasē, uzņēmumu pārbaudē vai importējot saraksta failu), pārlūks savā localStorage glabā saraksta nosaukumu un izveides laiku, kā arī katram uzņēmumam reģistrācijas numuru, nosaukumu saglabāšanas brīdī, pievienošanas laiku un jūsu piezīmi, ja tādu pievienojat: līdz 20 sarakstiem, katrā līdz 50 uzņēmumiem. Saraksti tiek veidoti tikai pēc jūsu darbības.",
          "Saraksti un piezīmes netiek nosūtīti mūsu serverim, netiek izmantoti analītikai vai reklāmai, nav sasaistīti ar kontu un nav pieejami citās ierīcēs. Atverot sarakstu, serverim tiek nosūtīti tikai uzņēmumu reģistrācijas numuri, lai ielādētu to pašreizējos datus; saraksta nosaukums un piezīmes netiek sūtīti. Kopīgošanas saites netiek veidotas: lapas adresē ir tikai nejaušs saraksta identifikators, kas darbojas tikai šajā pārlūkā, nevis nosaukums, uzņēmumi vai piezīmes. Kopīgot var lejupielādētu failu, un piezīmes tajā tiek iekļautas tikai tad, ja to izvēlaties.",
          "Saraksti glabājas, līdz tos dzēšat lapā Saglabātie uzņēmumi, šeit vai pārlūkā dzēšat šīs vietnes datus; privātās pārlūkošanas logā pārlūks tos parasti dzēš, aizverot logu. Notīrot nesen skatīto uzņēmumu vēsturi, saglabātie saraksti netiek dzēsti.",
        ],
        links: [{ label: "Saglabātie uzņēmumi", href: "/saved" }],
      },
      {
        id: "third-parties",
        title: "Ārējie resursi",
        paragraphs: [
          "Vietnes saskarnes fonti, atrašanās vietu simboli un kartes renderētājs tiek piegādāti no pašas vietnes. Arī sadaļas Karte fonu, slāņu attēlus un apzīmējumus, informāciju par kartē izvēlēto punktu, ortofoto, 3D modeli un vēsturiskās kartes pārlūkam piegādā mūsu serveris, tāpēc pārlūks kartes datiem neuzrunā ārējus pakalpojumus. Šie tīkla pieprasījumi ir nepieciešami izvēlētās kartes attēlošanai; tie var nonākt pārlūka parastajā kešatmiņā. Kartē neesam pievienojuši reklāmas vai analītikas integrācijas. Informācija par ārējo pakalpojumu saņemtajiem datiem ir privātuma politikā.",
          "Pirms pievienot ārējas kartes, iegultu saturu vai citus pakalpojumus, jāizvērtē to tīkla pieprasījumi, sīkdatnes un līdzīgas tehnoloģijas. Piekrišana neobligātai glabāšanai vai piekļuvei ierīcē jāsaņem pirms tās sākšanas.",
        ],
      },
      {
        id: "changes",
        title: "Ja tiek pievienotas neobligātas tehnoloģijas",
        paragraphs: [
          "Pirms to ieslēgšanas jānorāda katras tehnoloģijas nolūks, pakalpojuma sniedzējs, glabāšanas termiņš un izvēles iespējas. Atteikšanās nedrīkst liegt izmantot funkcijas, kurām neobligātā tehnoloģija nav vajadzīga. Piekrišanu jāvar atsaukt tikpat vienkārši, kā to sniegt.",
          "Pirms publiskas palaišanas jāveic gala mitināšanas vides pārbaude: infrastruktūras pakalpojums var pievienot tehnoloģijas, kas nav lietotnes kodā. Šī izstrādes versijas politika neapliecina vēl neizvēlētas mitināšanas vides darbību.",
        ],
        links: [
          {
            label: "DVI skaidrojums par sīkdatņu politiku",
            href: "https://www.dvi.gov.lv/lv/jaunums/dviskaidro-kas-ir-sikdatnu-politika",
          },
        ],
      },
    ],
  },
  corrections: {
    title: "Datu labošana un privātuma pieprasījumi",
    description:
      "Ziņojiet par nepareizu informāciju, sasaistījumu vai personas datu izmantošanu.",
    updatedAt,
    sections: [
      { id: "contact", title: "Saziņa", paragraphs: [previewContact] },
      {
        id: "include",
        title: "Kas jānorāda",
        paragraphs: [
          "Pievienojiet attiecīgās lapas saiti vai uzņēmuma reģistrācijas numuru, norādiet nepareizo lauku vai sasaistījumu un aprakstiet vajadzīgo labojumu. Ja iespējams, pievienojiet oficiāla avota saiti. Norādiet adresi, uz kuru atbildēt.",
          "Privātuma pieprasījumā paskaidrojiet, kuri jūsu dati ir skarti un vai lūdzat piekļuvi, labošanu, dzēšanu, apstrādes ierobežošanu vai iebilstat pret apstrādi. Iebilstot leģitīmajās interesēs balstītai apstrādei, norādiet savas konkrētās situācijas apstākļus.",
          "Nesūtiet personas kodu, pases kopiju vai citus liekus identifikatorus sākotnējā paziņojumā. Ja tiesību pieprasījumam vajadzīga papildu identitātes pārbaude, tai jābūt samērīgai un drošai.",
        ],
      },
      {
        id: "review",
        title: "Kā izskata pieprasījumu",
        paragraphs: [
          "Vispirms nošķir kļūdu avotā no kļūdas Salikums attēlojumā, aprēķinā vai personu sasaistīšanā. Mūsu sasaistījuma kļūdai nav vajadzīgs, lai vispirms tiktu grozīts valsts reģistrs. Ja kļūda ir avotā, izskaidro, pie kura datu turētāja vērsties, vienlaikus izvērtējot nepieciešamo rīcību mūsu vietnē.",
          "Apstrīdēts sasaistījums un lūgums ierobežot apstrādi jāizvērtē, negaidot nākamo pilno datu importu. Apstiprināts labojums jāņem vērā arī grafikos, saistītajos profilos un kešatmiņā. Izņemtu informāciju nedrīkst automātiski atjaunot, neņemot vērā pieprasījuma lēmumu.",
          "Datu subjektu tiesību pieprasījumiem parasti jāsniedz atbilde viena mēneša laikā. Ja piemērojams pagarinājums, iemeslu paziņo sākotnējā termiņā. Atbildē izskaidro lēmumu un turpmākās tiesību aizsardzības iespējas.",
        ],
      },
      {
        id: "authority",
        title: "Oficiālie dati un tiesību aizsardzība",
        paragraphs: [
          "Salikums nevar grozīt Uzņēmumu reģistra, VID vai cita valsts datu turētāja reģistru. Mēs varam labot mūsu apstrādi un attēlojumu. Faktiskam labojumam oficiālajā reģistrā jāizmanto attiecīgā datu turētāja kārtība.",
          "Ja uzskatāt, ka jūsu personas dati apstrādāti neatbilstoši, varat vērsties Datu valsts inspekcijā vai citā kompetentā uzraudzības iestādē. Pieprasījumu vispirms iesniegt Salikums nav obligāts priekšnoteikums sūdzības iesniegšanai.",
        ],
        links: [
          {
            label: "Datu valsts inspekcijas iesniegumu paraugi",
            href: "https://www.dvi.gov.lv/lv/iesniegumu-paraugi",
          },
          { label: "Privātuma politika", href: "/privacy" },
        ],
      },
    ],
  },
};

const configuredValue = (value: string | undefined) => value?.trim() || null;

/** Identity completeness only; `configured` must never be used as legal clearance. */
export function getLegalOperator() {
  const name = configuredValue(process.env.ATLAS_OPERATOR_NAME);
  const registrationNumber = configuredValue(
    process.env.ATLAS_OPERATOR_REGISTRATION_NUMBER,
  );
  const address = configuredValue(process.env.ATLAS_OPERATOR_ADDRESS);
  const operatorEmail = configuredValue(process.env.ATLAS_OPERATOR_EMAIL);
  const privacyEmail =
    configuredValue(process.env.ATLAS_PRIVACY_EMAIL) || operatorEmail;
  const email = operatorEmail || privacyEmail;
  const phone = configuredValue(process.env.ATLAS_OPERATOR_PHONE);
  return {
    name,
    registrationNumber,
    address,
    email,
    operatorEmail: email,
    privacyEmail,
    phone,
    configured: Boolean(name && address && email && privacyEmail),
  };
}

/** Read on the server; use dynamic rendering when operator settings change at runtime. */
export function getLegalDocument(key: LegalDocumentKey): LegalDocument {
  const operator = getLegalOperator();
  return {
    ...legalDocuments[key],
    sections: legalDocuments[key].sections.map((section) => {
      if (section.id === "operator" && operator.configured) {
        return {
          ...section,
          paragraphs: [
            [
              `Pakalpojuma sniedzējs un personas datu pārzinis: ${operator.name}.`,
              operator.registrationNumber
                ? `Reģistrācijas numurs: ${operator.registrationNumber}.`
                : null,
              `Adrese: ${operator.address}.`,
              `Saziņa: ${operator.email}.`,
              operator.phone ? `Tālrunis: ${operator.phone}.` : null,
              `Personas datu jautājumiem: ${operator.privacyEmail}.`,
            ]
              .filter(Boolean)
              .join(" "),
          ],
          links: [
            {
              label: "Sazināties par personas datiem",
              href: `mailto:${operator.privacyEmail}`,
            },
          ],
        };
      }
      if (section.id === "contact" && operator.privacyEmail) {
        return {
          ...section,
          paragraphs: [
            `Datu kļūdu un privātuma pieprasījumus var nosūtīt uz ${operator.privacyEmail}. Norādiet konkrēto lapu un pieprasījuma būtību; izmantojiet tālāk aprakstīto kārtību.`,
          ],
          links: [
            {
              label: "Rakstīt pieprasījumu",
              href: `mailto:${operator.privacyEmail}`,
            },
          ],
        };
      }
      return section;
    }),
  };
}
