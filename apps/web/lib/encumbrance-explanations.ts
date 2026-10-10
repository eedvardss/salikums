/**
 * Plain-Latvian explanations for the official encumbrance (apgrūtinājumu klasifikators,
 * MK 2006. gada 20. jūnija noteikumi Nr. 1069 / VZD) and TAPIS planning territory types.
 *
 * Each explanation says what the zone is and, where the law is clear, the typical
 * restriction with its article. The official name always stays available next to it.
 * Where the effect is not certain, only the nature of the zone is described.
 *
 * Law references (likumi.lv): Aizsargjoslu likums (AJL) defines the zones in 6.–32.4. pantā
 * and sets the restrictions in 35.–58.6. pantā; Civillikums 1130. un 1156.–1161. pants (servitūti).
 */

export type Severity = 0 | 1 | 2;
export type Explanation = {
  /** One short sentence: what it is and what it typically means for the owner. */
  title: string;
  /** Law and article, when the restriction is stated there. */
  basis?: string;
  /** 0 = informative or technical, 1 = worth knowing, 2 = a real restriction (shows an icon). */
  severity: Severity;
  /** Several of these in one place are shown as one merged item. */
  merge?: string;
  /** Items that other checks (risk rows) report from the same data. */
  topic?: string;
  /** How the explanation was found: exact rule, category fallback, or the official name only. */
  matched: "rule" | "category" | "official";
};

type Rule = {
  /** Matches the code (a prefix string or an exact list) or the official name. */
  code?: RegExp;
  name?: RegExp;
  title: string | ((name: string) => string);
  basis?: string;
  severity: Severity;
  merge?: string;
  topic?: string;
  category?: boolean;
};

const AJL = "Aizsargjoslu likums";
const ajl = (...articles: string[]) => `${AJL}, ${articles.join(" un ")} pants`;

const lower = (text: string) =>
  text.charAt(0).toLocaleLowerCase("lv") + text.slice(1);
export const capitalise = (text: string) =>
  text.charAt(0).toLocaleUpperCase("lv") + text.slice(1);

const monument = () => (name: string) =>
  `${capitalise(name)} — darbiem pieminekļa teritorijā vajag saskaņojumu ar Nacionālo kultūras mantojuma pārvaldi.`;

/** First match wins: exact codes first, then families, then wide fallbacks. */
const RULES: Rule[] = [
  // --- Kadastrālās vērtēšanas palīgteritorijas (nav ierobežojums) ---
  {
    code: /^8317/,
    title:
      "Tehniska atzīme zemes kadastrālās vērtības aprēķinam — pati par sevi ierobežojumu neuzliek.",
    severity: 0,
    merge: "technical",
  },

  // --- Servitūti ---
  {
    code: /^7315030/,
    title:
      "Ceļa servitūts — citam zemes gabalam ir tiesības šķērsot šo zemi; šajā joslā nevar būvēt tā, lai traucētu pāreju vai braukšanu.",
    basis: "Civillikums, 1130. un 1156.–1161. pants",
    severity: 1,
    merge: "servitudes",
  },
  {
    code: /^7315020/,
    title:
      "Ūdens lietošanas servitūts — citam zemes gabalam ir tiesības lietot ūdeni vai piekļūt tam caur šo zemi.",
    basis: "Civillikums, 1130. pants",
    severity: 1,
    merge: "servitudes",
  },
  {
    code: /^7315010/,
    title:
      "Ēku servitūts — citas personas ēkai ir noteiktas tiesības uz šo zemes daļu.",
    basis: "Civillikums, 1130. pants",
    severity: 1,
    merge: "servitudes",
  },
  {
    code: /^7315/,
    title:
      "Servitūta teritorija — citai personai ir noteiktas tiesības uz šo zemes daļu.",
    basis: "Civillikums, 1130. pants",
    severity: 1,
    merge: "servitudes",
    category: true,
  },

  // --- Kultūras mantojums ---
  {
    code: /^7314010700$/,
    title:
      "Kultūras piemineklis ar UNESCO pasaules mantojuma statusu — darbiem tajā vajag saskaņojumu ar Nacionālo kultūras mantojuma pārvaldi.",
    basis: "Likums “Par kultūras pieminekļu aizsardzību”",
    severity: 2,
    topic: "unesco",
  },
  {
    code: /^7314020202$/,
    title:
      "UNESCO pasaules mantojuma pieminekļa aizsardzības zona — būvniecībai un darbiem zonā jāņem vērā kultūras pieminekļu aizsardzības prasības.",
    basis: ajl("8.", "38."),
    severity: 2,
    topic: "monument-zone",
  },
  {
    code: /^731402/,
    title:
      "Kultūras pieminekļa aizsardzības zona — zonā ierobežota saimnieciskā darbība, būvniecībai parasti vajag saskaņojumu ar Nacionālo kultūras mantojuma pārvaldi.",
    basis: ajl("8.", "38."),
    severity: 2,
    topic: "monument-zone",
  },
  {
    code: /^731401/,
    title: monument(),
    basis: "Likums “Par kultūras pieminekļu aizsardzību”",
    severity: 2,
    merge: "monuments",
    topic: "monument",
  },
  {
    code: /^7313140/,
    title:
      "Kultūras pieminekļu rezervāts vai īpaši aizsargājama kultūrvēsturiska teritorija — apbūvi un darbus nosaka teritorijas aizsardzības noteikumi.",
    severity: 2,
    topic: "monument",
  },

  // --- Īpaši aizsargājamās dabas teritorijas ---
  {
    code: /^7313(0[1-7])/,
    title: (name) =>
      `${capitalise(name)} — saimnieciskās darbības ierobežojumus nosaka šīs teritorijas aizsardzības un izmantošanas noteikumi.`,
    basis: "Likums “Par īpaši aizsargājamām dabas teritorijām”",
    severity: 2,
    topic: "nature-cadastre",
  },
  {
    code: /^7313080300$/,
    title:
      "Aizsargājams koks (dižkoks) — kokam un tā saknēm jāsaglabā; darbus ap to nosaka dabas pieminekļa aizsardzības noteikumi.",
    basis: "Likums “Par īpaši aizsargājamām dabas teritorijām”",
    severity: 2,
    topic: "nature-cadastre",
  },
  {
    code: /^731308/,
    title: (name) =>
      `${capitalise(name)} — dabas pieminekļa teritorija ar savu aizsardzības režīmu.`,
    basis: "Likums “Par īpaši aizsargājamām dabas teritorijām”",
    severity: 2,
    topic: "nature-cadastre",
  },
  {
    code: /^7313100/,
    title: (name) =>
      `${capitalise(name)} — īpaši aizsargājamu sugu vai biotopu teritorija, kur saimnieciskā darbība ierobežota.`,
    severity: 2,
    topic: "nature-cadastre",
  },
  {
    code: /^7313110/,
    title:
      "Īpaši aizsargājams meža iecirknis vai bioloģiski vērtīga mežaudze — meža apsaimniekošanā ir ierobežojumi.",
    severity: 2,
    topic: "nature-cadastre",
  },
  {
    code: /^7313120/,
    title:
      "Meža aizsargjosla ap pilsētu — joslā ierobežota degvielas, mēslojuma un kokmateriālu glabāšana ārpus noteiktām vietām.",
    basis: ajl("11.", "41."),
    severity: 1,
  },
  {
    code: /^7313090/,
    title:
      "Teritorijā plānošanas dokuments ierobežo būvniecību — pirms jebkādas būvniecības pārbaudi plānojuma noteikumus.",
    basis: "Teritorijas attīstības plānošanas likums",
    severity: 2,
  },
  {
    code: /^7313/,
    title: (name) => `${capitalise(name)} — dabas aizsardzības teritorija.`,
    severity: 2,
    topic: "nature-cadastre",
    category: true,
  },

  // --- Vides un dabas resursu aizsargjoslas ---
  {
    code: /^7311020400$/,
    title:
      "Applūstoša teritorija (applūst vidēji reizi 10 gados) — būvniecība šeit ir ierobežota.",
    basis: ajl("7.", "37."),
    severity: 2,
    topic: "flood10",
  },
  {
    code: /^7311010/,
    title: (name) =>
      `${capitalise(name)} — jūras krasta aizsargjosla, kurā ierobežota jaunu ēku būvniecība un citas darbības.`,
    basis: ajl("6.", "36."),
    severity: 2,
  },
  {
    code: /^73110(20|2[0-9])/,
    title: (name) =>
      /ūdenstilp|ūdensobjekt/i.test(name)
        ? "Ūdenstilpes aizsargjosla — joslā ierobežota jaunu ēku būvniecība, mežizstrāde, atkritumu novietošana un degvielas uzpildes vietas."
        : "Upes vai strauta aizsargjosla — joslā ierobežota jaunu ēku būvniecība, mežizstrāde, atkritumu novietošana un degvielas uzpildes vietas.",
    basis: ajl("7.", "37."),
    severity: 2,
  },
  {
    code: /^7311050/,
    title:
      "Tauvas josla gar ūdeņiem — krasta josla, kurā jānodrošina publiska piekļuve ūdenim.",
    severity: 1,
  },
  {
    code: /^7311080/,
    title:
      "Aizsargjosla ap purvu — joslā meža apsaimniekošanu regulē Meža likums.",
    basis: ajl("7.¹", "37.¹"),
    severity: 1,
  },
  {
    code: /^731109(01|04|07)00$/,
    title:
      "Stingra režīma aizsargjosla ap ūdens ņemšanas vietu — joslā aizliegta citāda darbība, kas nav saistīta ar ūdens ņemšanu.",
    basis: ajl("9.", "39."),
    severity: 2,
  },
  {
    code: /^731109/,
    title:
      "Aizsargjosla ap ūdens ņemšanas vietu — joslā ierobežota degvielas uzpilde, atkritumu novietošana un mēslojuma vai pesticīdu lietošana.",
    basis: ajl("9.", "39."),
    severity: 2,
  },
  {
    code: /^731103/,
    title:
      "Aizsargjosla ap hidrometeoroloģisko novērojumu vietu — jebkura darbība joslā jāsaskaņo ar valsts vides dienestu.",
    basis: ajl("15.", "44."),
    severity: 1,
  },
  {
    code: /^731107/,
    title:
      "Drošības aizsargjosla ap aizsprostu — joslā ierobežota zveja, laivošana, būvniecība un dziļi zemes darbi bez īpašnieka saskaņojuma.",
    basis: ajl("32.", "58."),
    severity: 2,
  },
  {
    code: /^731106/,
    title:
      "Aizsargjosla ap aizsprosta mērierīci — joslā ierobežoti zemes darbi, urbšana un materiālu glabāšana.",
    basis: `${AJL}, 23. un 51. pants`,
    severity: 1,
  },
  {
    code: /^731104(09|10)00$/,
    title:
      "Ūdensnotekas (meliorācijas grāvja) aizsargjosla — joslā ierobežota atkritumu novietošana, sitienu darbi un koki, kas traucē uzturēšanu.",
    basis: `${AJL}, 18. un 47. pants`,
    severity: 1,
  },
  {
    code: /^731104/,
    title:
      "Meliorācijas būves aizsargjosla — joslā ierobežota atkritumu novietošana, sitienu darbi un koki, kas traucē uzturēšanu.",
    basis: `${AJL}, 18. un 47. pants`,
    severity: 1,
  },
  {
    code: /^7311/,
    title: (name) =>
      `${capitalise(name)} — vides un dabas resursu aizsargjosla.`,
    basis: `${AJL}, 5. pants`,
    severity: 1,
    category: true,
  },

  // --- Ekspluatācijas aizsargjoslas: inženiertīkli ---
  {
    code: /^73120502/,
    title:
      "Elektrokabeļa aizsargjosla — dziļi zemes darbi un sitienu darbi joslā jāsaskaņo ar tīkla turētāju.",
    basis: ajl("16.", "45."),
    severity: 1,
    merge: "utilities",
  },
  {
    code: /^731205(01|06|08)/,
    title:
      "Elektrolīnijas (gaisvadu) aizsargjosla — joslā ierobežota augstas tehnikas izmantošana, koku augšana un būvniecība.",
    basis: ajl("16.", "45."),
    severity: 1,
    merge: "utilities",
  },
  {
    code: /^731205/,
    title:
      "Elektrotīkla iekārtas aizsargjosla — joslā ierobežoti zemes darbi un materiālu glabāšana, jānodrošina piekļuve tīkla turētājam.",
    basis: ajl("16.", "45."),
    severity: 1,
    merge: "utilities",
  },
  {
    code: /^73120101/,
    title:
      "Ūdensvada aizsargjosla — joslā ierobežoti sitienu darbi, smagu priekšmetu mešana un kodīgu vielu glabāšana.",
    basis: ajl("19.", "48."),
    severity: 1,
    merge: "utilities",
  },
  {
    code: /^731201(02|03)/,
    title:
      "Kanalizācijas vada aizsargjosla — joslā ierobežoti sitienu darbi un kodīgu vielu vai degvielas glabāšana.",
    basis: ajl("19.", "48."),
    severity: 1,
    merge: "utilities",
  },
  {
    code: /^731201(04|10)/,
    title:
      "Drenu, grāvju vai zemteku aizsargjosla — joslā ierobežota atkritumu novietošana, sitienu darbi un koki, kas traucē uzturēšanu.",
    basis: ajl("18.", "47."),
    severity: 1,
    merge: "utilities",
  },
  {
    code: /^731204(07|06|09)/,
    title:
      "Sakaru iekārtas (aku, skapja vai uzmavas) aizsargjosla — zemes darbi tuvumā jāsaskaņo ar tīkla turētāju.",
    basis: ajl("14.", "43."),
    severity: 1,
    merge: "utilities",
  },
  {
    code: /^7312040301$/,
    title:
      "Radiomonitoringa punkta aizsargjosla — būvēm virs 20 m vajag saskaņojumu.",
    basis: ajl("14.", "43."),
    severity: 1,
    merge: "utilities",
  },
  {
    code: /^7312040(3|8)/,
    title:
      "Sakaru torņa vai antenu masta aizsargjosla — joslā ierobežota būvniecība un zemes darbi.",
    basis: ajl("14.", "43."),
    severity: 1,
    merge: "utilities",
  },
  {
    code: /^7312040(2|5)/,
    title:
      "Sakaru līnijas (gaisvadu vai kuģojamā ūdenī) aizsargjosla — joslā ierobežota būvniecība, koku stādīšana un smagas kravas zem līnijām.",
    basis: ajl("14.", "43."),
    severity: 1,
    merge: "utilities",
  },
  {
    code: /^7312040400$/,
    title:
      "Jūras sakaru kabeļa aizsargjosla — joslā ierobežota enkurošana un zemūdens darbi.",
    basis: ajl("14.", "43."),
    severity: 1,
    merge: "utilities",
  },
  {
    code: /^731204/,
    title:
      "Sakaru kabeļu aizsargjosla — zemes darbi (rakšana, sprādzieni) joslā jāsaskaņo ar tīkla turētāju.",
    basis: ajl("14.", "43."),
    severity: 1,
    merge: "utilities",
  },
  {
    code: /^7312060300$/,
    title:
      "Drošības josla ap lielu virszemes siltumvadu — joslā ierobežota jaunu dzīvojamo ēku, skolu, rotaļu laukumu un publisku pasākumu izvietošana.",
    basis: ajl("32.⁴", "58.⁴"),
    severity: 2,
  },
  {
    code: /^731206/,
    title:
      "Siltumvada aizsargjosla — būvniecība un dziļi zemes darbi joslā jāsaskaņo ar tīkla turētāju.",
    basis: ajl("17.", "46."),
    severity: 1,
    merge: "utilities",
  },
  {
    code: /^731202/,
    title:
      "Gāzes objekta drošības aizsargjosla — joslā ir stingrāki ierobežojumi jaunai apbūvei un cilvēku pulcēšanai.",
    basis: ajl("29.", "58.²"),
    severity: 2,
  },
  {
    code: /^731208/,
    title:
      "Gāzesvada vai gāzes iekārtas aizsargjosla — būvniecība, sprādzieni un degošu vielu glabāšana joslā tikai ar gāzes turētāja saskaņojumu.",
    basis: ajl("22.", "56."),
    severity: 1,
    merge: "utilities",
  },
  {
    code: /^731209/,
    title:
      "Drošības aizsargjosla ap naftas vai bīstamo vielu objektu — joslā ierobežota būvniecība, nojaukšana un dziļi zemes darbi bez turētāja saskaņojuma.",
    basis: ajl("30.", "57."),
    severity: 2,
  },
  {
    code: /^7312030601$/,
    title:
      "Drošības josla gar dzelzceļu, pa kuru pārvadā naftu vai bīstamas vielas — joslā ierobežota jaunu dzīvojamo ēku, skolu un rotaļu laukumu izvietošana.",
    basis: ajl("32.³", "58.³"),
    severity: 2,
  },

  // --- Ceļi un dzelzceļi ---
  {
    code: /^7312030100$/,
    title:
      "Ielas vai ceļa sarkanā līnija — teritorija, kas noteikta ielas vai ceļa vajadzībām.",
    basis: ajl("13.", "42."),
    severity: 1,
    merge: "roads",
  },
  {
    code: /^7312030[23]/,
    title:
      "Autoceļa aizsargjosla — koku ciršana un būvniecība joslā jāsaskaņo ar ceļa turētāju.",
    basis: ajl("13.", "42."),
    severity: 1,
    merge: "roads",
  },
  {
    code: /^7312030[45]/,
    title:
      "Dzelzceļa aizsargjosla — joslā ierobežota būvniecība un darbības, kas pasliktina redzamību; jāsaskaņo ar dzelzceļa turētāju.",
    basis: ajl("13.", "42."),
    severity: 1,
    merge: "roads",
  },
  {
    code: /^731203/,
    title: "Ielas, ceļa vai dzelzceļa aizsargjosla.",
    basis: ajl("13.", "42."),
    severity: 1,
    merge: "roads",
    category: true,
  },

  // --- Navigācija ---
  {
    code: /^7312070202$/,
    title:
      "Aviācijas radionavigācijas iekārtas tālās ietekmes zona — būvēm un iekārtām, kas var traucēt iekārtas darbu (piem., augstām antenām), jāņem vērā ierobežojumi.",
    basis: ajl("21.", "50."),
    severity: 1,
  },
  {
    code: /^7312070(1|2)/,
    title:
      "Aizsargjosla ap navigācijas iekārtu — joslā ierobežotas būves un iekārtas, kas var traucēt tās darbu.",
    basis: ajl("21.", "50."),
    severity: 1,
  },
  {
    code: /^731207/,
    title:
      "Aizsargjosla ap valsts aizsardzības vai militāro novērošanas iekārtu — joslā ierobežotas būves un iekārtas, kas var traucēt tās darbu.",
    basis: ajl("21.", "50."),
    severity: 1,
  },
  {
    code: /^7312/,
    title: (name) =>
      `${capitalise(name)} — aizsargjosla, kurā darbus un būvniecību nosaka tīkla vai objekta turētāja prasības.`,
    basis: ajl("12.", "35."),
    severity: 1,
    category: true,
  },

  // --- Citas aizsargjoslas ---
  {
    code: /^7316030100$/,
    title:
      "Valsts aizsardzības objekta aizsargjosla — saimnieciskai darbībai, būvniecībai un zemes izmantošanas maiņai vajag Aizsardzības ministrijas saskaņojumu.",
    basis: ajl("23.¹", "58.⁵"),
    severity: 2,
  },
  {
    code: /^731612(01)00$/,
    title:
      "Valsts robežas josla — kailcirtei un dažkārt īpašuma atsavināšanai vajag Aizsardzības ministrijas saskaņojumu.",
    basis: ajl("23.³", "58.⁶"),
    severity: 2,
  },
  {
    code: /^731612/,
    title:
      "Pierobežas teritorija — robežas uzraudzības josla, kurā var būt papildu režīms.",
    severity: 1,
  },
  {
    code: /^731601/,
    title:
      "Ģeodēziskā tīkla punkta aizsargjosla — nedrīkst bloķēt piekļuvi punktam; darbi tā tuvumā jāsaskaņo ar atbildīgo iestādi.",
    basis: ajl("20.", "49."),
    severity: 1,
  },
  {
    code: /^731610/,
    title:
      "Aizsargjosla ap teleskopu — joslā ierobežota radioraidošo iekārtu un spēcīgu gaismas avotu izmantošana.",
    basis: ajl("23.²", "51.¹"),
    severity: 1,
  },
  {
    code: /^7316080100$/,
    title:
      "Kapsētas sanitārā aizsargjosla — joslā ierobežota jaunu dzeramā ūdens ņemšanas vietu ierīkošana un atkritumu izgāztuves.",
    basis: ajl("25.", "52."),
    severity: 1,
  },
  {
    code: /^7316090/,
    title:
      "Dzīvnieku kapsētas sanitārā aizsargjosla — joslā ierobežoti darbi, kas var izraisīt applūšanu vai paaugstināt gruntsūdeņus.",
    basis: ajl("26.", "53."),
    severity: 1,
  },
  {
    code: /^731606/,
    title: (name) =>
      /notekūdeņ|atkritum|blakusprodukt|filtrācij/i.test(name)
        ? "Sanitārā aizsargjosla ap notekūdeņu, atkritumu vai blakusproduktu objektu — joslā ierobežota jaunu ēku būvniecība un dzeramā ūdens ņemšanas vietas."
        : "Sanitārā aizsargjosla — joslā ierobežota jaunu ēku būvniecība un dzeramā ūdens ņemšanas vietas.",
    basis: ajl("28.", "55."),
    severity: 2,
  },
  {
    code: /^7316040/,
    title:
      "Zem zemes atrodas valsts nozīmes zemes dzīļu nogabals — zemes virsmas izmantošanu tas pats par sevi neierobežo, bet dzīļu izmantošanu regulē atsevišķi.",
    severity: 0,
  },
  {
    code: /^7316110/,
    title:
      "Gājēju ceļš (celiņš), kas paredzēts sabiedrības piekļuvei publiskai teritorijai — šajā zemes daļā jāļauj publiska pāreja.",
    severity: 1,
  },
  {
    code: /^7316/,
    title: (name) =>
      `${capitalise(name)} — aizsargjosla vai ierobežojumu teritorija.`,
    basis: AJL,
    severity: 1,
    category: true,
  },
  {
    code: /^73/,
    title: (name) => `${capitalise(name)}.`,
    severity: 1,
    category: true,
  },
];

/** Land-use designations and special-rule territories from TAPIS planning documents. */
const PLANNING_RULES: Rule[] = [
  // TIN codes (1020…) are generic classes: each municipal plan gives its own names to them,
  // so the sentence follows the plan's own name for the territory, never the code alone.
  {
    code: /^1020/,
    name: /spēkā esoša detālplānojuma/i,
    title:
      "Spēkā esoša detālplānojuma teritorija — apbūvi nosaka detālplānojums.",
    severity: 1,
  },
  {
    code: /^1020/,
    name: /izstrādājams (detāl|lokāl)plānojums/i,
    title: (name) =>
      "Pirms apbūves plānojums paredz izstrādāt detālplānojumu vai lokālplānojumu.",
    severity: 1,
  },
  {
    code: /^1020/,
    name: /ūdensapgād|kanalizācij|ūdenssaimniec/i,
    title: (name) =>
      "Plānojumā šeit paredzēta centralizēta ūdensapgāde vai kanalizācija.",
    severity: 1,
  },
  {
    code: /^1020/,
    name: /trokšņ/i,
    title: (name) =>
      "Plānojumā atzīmēta paaugstināta trokšņa līmeņa teritorija.",
    severity: 1,
  },
  {
    code: /^1020/,
    name: /degradēt/i,
    title: (name) =>
      "Plānojumā atzīta degradēta teritorija, ko paredzēts sakārtot vai pārveidot.",
    severity: 1,
  },
  {
    code: /^1020/,
    name: /lauksaimniecības teritorija/i,
    title: (name) =>
      "Plānojumā noteikta lauksaimniecības teritorija — izmantošanas un apbūves noteikumus skati teritorijas plānojumā.",
    severity: 1,
  },
  {
    code: /^1020/,
    name: /ainaviski vērtīg|kultūrvēsturisk|dabas|aizsardzības zona|piemineklis/i,
    title: (name) =>
      `${capitalise(name)} — plānojumā atzīmēta vērtība ar īpašiem nosacījumiem.`,
    severity: 1,
  },
  {
    code: /^1020/,
    name: /infrastruktūras attīstības|ielu|ceļu|ceļi/i,
    title: (name) =>
      "Plānojumā rezervēta teritorija ielu, ceļu vai citu tīklu attīstībai.",
    severity: 1,
  },
  {
    code: /^1020/,
    name: /zemes dzīļu|derīgo izrakteņu/i,
    title: (name) =>
      "Teritorijā ir zemes dzīļu izmantošanas vai izrakteņu ieguves atļauja.",
    severity: 1,
  },
  {
    code: /^1020/,
    name: /vēja (parku|elektrostaciju)/i,
    title: (name) =>
      `${capitalise(name)} — vēja enerģijas nosacījumi pēc plānojuma.`,
    severity: 1,
  },
  {
    code: /^1020/,
    title: (name) =>
      `${capitalise(name)} — plānojumā noteikti īpaši nosacījumi; skati teritorijas plānojumu.`,
    severity: 1,
    category: true,
  },
  {
    code: /^5209020/,
    title: (name) =>
      `Netālu ir ${lower(name)} — ap to var būt sanitārā aizsargjosla ar ierobežojumiem.`,
    severity: 1,
  },
  {
    code: /^6211040001$/,
    title:
      "Netālu ir degvielas uzpildes stacija — ap to var būt drošības aizsargjosla.",
    severity: 1,
  },
  {
    code: /^52080700/,
    title: (name) =>
      `Netālu ir objekts (${lower(name)}) — ap to var būt sanitārā aizsargjosla ar ierobežojumiem.`,
    severity: 1,
  },
  {
    code: /^6401/,
    title:
      "Netālu ir naftas vai bīstamo vielu objekts — ap to var būt drošības aizsargjosla.",
    severity: 1,
  },
];

function pick(rules: Rule[], code: string, name: string): Explanation {
  for (const rule of rules) {
    if (rule.code && !rule.code.test(code)) continue;
    if (rule.name && !rule.name.test(name)) continue;
    const title =
      typeof rule.title === "function" ? rule.title(name) : rule.title;
    return {
      title,
      basis: rule.basis,
      severity: rule.severity,
      merge: rule.merge,
      topic: rule.topic,
      matched: rule.category ? "category" : "rule",
    };
  }
  return {
    title: capitalise(name) || "Apgrūtinājums",
    severity: 1,
    matched: "official",
  };
}

/** A VZD encumbrance (code + official name) in plain words. */
export function explainEncumbrance(code: string, officialName: string) {
  return pick(RULES, code.trim(), officialName.trim());
}

/** A TAPIS special-rule or risk territory (code + category name) in plain words. */
export function explainPlanning(code: string, categoryName: string) {
  const planning = pick(PLANNING_RULES, code.trim(), categoryName.trim());
  if (/^1020/.test(code)) planning.merge = "tin";
  // TAPIS restriction layers reuse the VZD classifier codes.
  return planning.matched === "official" && /^73/.test(code)
    ? pick(RULES, code.trim(), categoryName.trim())
    : planning;
}

/** The land-use zones of a municipal plan in short everyday words, by official zone name. */
const ZONES: [RegExp, string][] = [
  [/savrupmāju/i, "savrupmāju (privātmāju) apbūve"],
  [/mazstāvu dzīvojam/i, "mazstāvu dzīvojamā apbūve"],
  [/daudzstāvu dzīvojam/i, "daudzstāvu dzīvojamā apbūve"],
  [/jauktas centra/i, "jaukta centra apbūve (dzīvošana, birojs, tirdzniecība)"],
  [
    /publiskās apbūves/i,
    "publiskā apbūve (iestādes, tirdzniecība, izglītība u.c.)",
  ],
  [/rūpniecisk/i, "rūpnieciskā apbūve"],
  [/transporta infrastrukt/i, "transporta infrastruktūra"],
  [/tehniskās apbūves/i, "tehniskā apbūve (inženierkomunikāciju objekti)"],
  [
    /dabas un apstādījumu/i,
    "dabas un apstādījumu teritorija (parki, zaļās zonas)",
  ],
  [/mežu teritor/i, "meža teritorija"],
  [/lauksaimniecības teritor/i, "lauksaimniecības teritorija"],
  [/ūdeņu teritor/i, "ūdeņu teritorija"],
];

/**
 * "Plānotā izmantošana: …" for a zoning value such as "DzM · Mazstāvu dzīvojamās apbūves
 * teritorija". Unknown zones keep their official name.
 */
export function explainZone(value: string) {
  const [code, ...rest] = value.split(" · ");
  const name = rest.join(" · ") || code;
  const known = ZONES.find(([pattern]) => pattern.test(name));
  const index = rest.length ? code : "";
  return {
    text: known ? known[1] : lower(name),
    index,
    official: name,
  };
}

/** Apgrūtinājuma kodi, kuriem ir paskaidrojums ar likuma atsauci (testiem un pārskatam). */
export function isExplained(code: string, officialName = "") {
  return explainEncumbrance(code, officialName).matched !== "official";
}
