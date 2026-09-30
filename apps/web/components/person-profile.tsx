"use client";
import { useState } from "react";
import Link from "next/link";
import {
  ArrowLeft,
  ArrowUpRight,
  ChevronDown,
  Info,
  UserRound,
  Building2,
  LoaderCircle,
} from "lucide-react";
import type { PersonOverview } from "@/lib/types";
import { date, number } from "@/lib/format";
import { roleLabel, roleDetails, roleDate, roleDateTitle } from "./people";
import ProfessionalMatches from "./professional-matches";

function shortCompany(name: string) {
  return name.match(/[“"]([^”"]+)[”"]/)?.[1] || name;
}
function PersonNetwork({ data }: { data: PersonOverview }) {
  const companies = data.associations.slice(0, 8);
  const height = Math.max(220, companies.length * 64 + 32);
  return (
    <>
      <div className="person-network" style={{ height }}>
        <svg
          viewBox={`0 0 1000 ${height}`}
          preserveAspectRatio="none"
          aria-hidden="true"
        >
          {companies.map((entry, i) => (
            <path
              key={entry.company.registration_number}
              d={`M 210 ${height / 2} C 420 ${height / 2}, 420 ${i * 64 + 48}, 560 ${i * 64 + 48}`}
              fill="none"
              stroke="#cdd9d1"
              strokeWidth="1.3"
            />
          ))}
        </svg>
        <div className="person-network-root">
          <span>
            <UserRound size={23} />
          </span>
          <strong>{data.name}</strong>
        </div>
        {companies.map((entry, i) => (
          <Link
            className="person-network-company"
            key={entry.company.registration_number}
            href={`/company/${entry.company.registration_number}`}
            style={{ top: i * 64 + 28 }}
            title={entry.company.name}
          >
            <Building2 size={18} />
            <span>{shortCompany(entry.company.name)}</span>
            <ArrowUpRight size={12} />
          </Link>
        ))}
      </div>
      {data.company_count > companies.length && (
        <p className="network-limit">
          Grafikā {number(companies.length)} no {number(data.company_count)}{" "}
          uzņēmumiem. Pārējie pieejami uzņēmumu sarakstā.
        </p>
      )}
    </>
  );
}

export default function PersonProfile({
  data,
  searchQuery = "",
}: {
  data: PersonOverview;
  searchQuery?: string;
}) {
  const [associations, setAssociations] = useState(data.associations);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [candidates, setCandidates] = useState(data.candidates.items);
  const [loadingCandidates, setLoadingCandidates] = useState(false);
  const [candidateError, setCandidateError] = useState("");
  async function loadCandidates() {
    if (loadingCandidates) return;
    setLoadingCandidates(true);
    setCandidateError("");
    try {
      const response = await fetch(
        `/api/v1/people/${encodeURIComponent(data.reference)}?limit=1&candidate_offset=${candidates.length}`,
      );
      if (!response.ok) throw new Error();
      const next: PersonOverview = await response.json();
      setCandidates((current) => [
        ...current,
        ...next.candidates.items.filter(
          (item) =>
            !current.some((existing) => existing.reference === item.reference),
        ),
      ]);
    } catch {
      setCandidateError("Neizdevās ielādēt sakritības. Mēģini vēlreiz.");
    } finally {
      setLoadingCandidates(false);
    }
  }
  async function loadMore() {
    if (loading) return;
    setLoading(true);
    setError("");
    try {
      const response = await fetch(
        `/api/v1/people/${encodeURIComponent(data.reference)}?limit=${data.limit}&offset=${associations.length}`,
      );
      if (!response.ok) throw new Error();
      const next: PersonOverview = await response.json();
      setAssociations((current) => [
        ...current,
        ...next.associations.filter(
          (entry) =>
            !current.some(
              (item) =>
                item.company.registration_number ===
                entry.company.registration_number,
            ),
        ),
      ]);
    } catch {
      setError("Neizdevās ielādēt pārējos uzņēmumus. Mēģini vēlreiz.");
    } finally {
      setLoading(false);
    }
  }
  return (
    <main id="main" className="profile person-profile">
      <nav className="profile-breadcrumb" aria-label="Atpakaļ">
        <Link
          href={
            searchQuery
              ? `/people?q=${encodeURIComponent(searchQuery)}`
              : "/people"
          }
        >
          <ArrowLeft size={15} />
          Personu meklēšana
        </Link>
        <Link href={`/company/${data.origin_company.registration_number}`}>
          {shortCompany(data.origin_company.name)}
        </Link>
      </nav>
      <section className="person-heading">
        <h1>{data.name}</h1>
        <p className="person-match-note">
          <Info size={14} />
          {data.match_method === "name_mask"
            ? "Lomas sasaistītas pēc vārda un papildu avota datiem."
            : "Šim ierakstam nepietiek datu citu lomu drošai sasaistīšanai."}
        </p>
      </section>
      <dl className="person-stats" aria-label="Sasaistīto lomu kopsavilkums">
        <div>
          <dt>Uzņēmumi</dt>
          <dd>{number(data.company_count)}</dd>
        </div>
        <div>
          <dt>Aktīvi uzņēmumi</dt>
          <dd>{number(data.active_company_count)}</dd>
        </div>
        <div>
          <dt>Lomu ieraksti</dt>
          <dd>{number(data.role_count)}</dd>
        </div>
      </dl>
      {data.professional_matches?.total > 0 && (
        <ProfessionalMatches
          reference={data.reference}
          initial={data.professional_matches}
        />
      )}
      <section
        className="person-companies"
        aria-labelledby="person-companies-heading"
      >
        <h2 id="person-companies-heading">Uzņēmumi un lomas</h2>
        <ul className="person-company-list">
          {associations.map((entry) => (
            <li key={entry.company.registration_number}>
              <div className="person-company-heading">
                <h3>
                  <Link href={`/company/${entry.company.registration_number}`}>
                    {entry.company.name}
                    <ArrowUpRight size={14} />
                  </Link>
                </h3>
                <div className="person-company-meta">
                  <span
                    className={`status ${entry.company.status === "active" ? "active" : "inactive"}`}
                  >
                    <i />
                    {entry.company.status === "active" ? "Aktīvs" : "Neaktīvs"}
                  </span>
                  <span>{entry.company.registration_number}</span>
                </div>
              </div>
              <ul className="people-roles person-company-roles">
                {entry.roles.map((role) => (
                  <li key={`${role.source_kind}:${role.id}`}>
                    <span className="people-role-name">{roleLabel(role)}</span>
                    <span className="people-role-detail">
                      {roleDetails(role)}
                    </span>
                    <span
                      className="people-role-date"
                      title={roleDateTitle(role)}
                    >
                      {roleDate(role)}
                    </span>
                  </li>
                ))}
              </ul>
              {entry.history &&
                (entry.history.former_name_count > 0 ||
                  entry.history.reorganization_count > 0) && (
                  <details className="person-company-history">
                    <summary>
                      Uzņēmuma vēsture <ChevronDown size={13} />
                    </summary>
                    <ul>
                      {entry.history.former_names.map((item) => (
                        <li key={`${item.name}:${item.until}`}>
                          <span>{item.name}</span>
                          <small>
                            {item.until
                              ? `Nosaukums līdz ${date(item.until)}`
                              : "Iepriekšējais nosaukums"}
                          </small>
                        </li>
                      ))}
                      {entry.history.reorganizations.map((item) => (
                        <li
                          key={`${item.source_company_number}:${item.target_company_number}:${item.registered_on}:${item.type}`}
                        >
                          <span>
                            {item.type || "Reorganizācija"} ·{" "}
                            {item.source_company_number} →{" "}
                            {item.target_company_number}
                          </span>
                          <small>
                            {item.registered_on
                              ? `Reģistrēts ${date(item.registered_on)}`
                              : ""}
                          </small>
                        </li>
                      ))}
                    </ul>
                    {(entry.history.former_name_count >
                      entry.history.former_names.length ||
                      entry.history.reorganization_count >
                        entry.history.reorganizations.length) && (
                      <p>
                        Pārskatā redzami jaunākie vēstures ieraksti. Visi
                        ieraksti — uzņēmuma datos.
                      </p>
                    )}
                    <Link
                      href={`/company/${entry.company.registration_number}`}
                    >
                      Uzņēmuma dati un avoti <ArrowUpRight size={12} />
                    </Link>
                  </details>
                )}
            </li>
          ))}
        </ul>
        {error && (
          <p role="alert" className="person-load-error">
            {error}
          </p>
        )}
        {associations.length < data.company_count && (
          <button
            className="person-load-more"
            onClick={loadMore}
            disabled={loading}
          >
            {loading ? (
              <>
                <LoaderCircle size={14} className="spin" />
                Ielādē…
              </>
            ) : (
              <>
                Vēl uzņēmumi · {number(associations.length)} no{" "}
                {number(data.company_count)}
                <ChevronDown size={14} />
              </>
            )}
          </button>
        )}
      </section>
      {data.candidates.total > 0 && (
        <details className="disclosure person-candidates">
          <summary>
            <div>
              <h2>
                Iespējamās vārda sakritības · {number(data.candidates.total)}
              </h2>
            </div>
            <ChevronDown size={20} />
          </summary>
          <div className="disclosure-content">
            <p className="empty-inline">
              Nav iekļautas uzņēmumu skaitā vai grafikā. Var attiekties uz citām
              personām.
            </p>
            <ul className="person-candidate-list">
              {candidates.map((candidate) => (
                <li key={candidate.reference}>
                  <Link
                    href={`/person/${encodeURIComponent(candidate.reference)}`}
                  >
                    <span>
                      <strong>{candidate.name}</strong>
                      <small>
                        {candidate.company_name}
                        {candidate.company_count > 1
                          ? ` · ${number(candidate.company_count)} uzņēmumi`
                          : ""}
                      </small>
                    </span>
                    <ArrowUpRight size={14} />
                  </Link>
                </li>
              ))}
            </ul>
            {candidateError && (
              <p role="alert" className="person-load-error">
                {candidateError}
              </p>
            )}
            {candidates.length < data.candidates.total && (
              <button
                className="person-load-more"
                onClick={loadCandidates}
                disabled={loadingCandidates}
              >
                {loadingCandidates ? "Ielādē…" : "Vēl sakritības"}
                <ChevronDown size={14} />
              </button>
            )}
          </div>
        </details>
      )}
      <details className="disclosure person-network-section">
        <summary>
          <div>
            <h2>Saistību grafiks</h2>
          </div>
          <ChevronDown size={20} />
        </summary>
        <div className="disclosure-content">
          <PersonNetwork data={{ ...data, associations }} />
        </div>
      </details>
      <details className="statement-info person-source-info">
        <summary>
          <Info size={13} />
          Datu avoti un aktualitāte
        </summary>
        <p>
          Avota kopija: {date(data.snapshot_at)}. Šeit apkopotas publicētās
          amatpersonu, dalībnieku, akcionāru un patieso labuma guvēju lomas.
        </p>
        <p>
          Lomu sasaistīšanai nepieciešams sakrītošs vārds un uzvārds un avotā
          publicētā personas koda daļa. Daļēji identifikācijas dati nav unikāli,
          tāpēc sasaistīšana nav oficiāls identitātes apstiprinājums. Pretrunīgi
          dati un tikai vārda sakritības netiek automātiski apvienotas. Vārdu
          secību koriģē tikai pēc avotā atsevišķi norādīta vārda un uzvārda.
        </p>
        <p>
          Uzņēmuma statuss nenorāda uz konkrētās lomas spēkā esamību. Datu
          kopija var neietvert iepriekšējās lomas un uzņēmumus; šis nav pilns
          personas vēstures reģistrs.
        </p>
        <ul>
          {data.sources.map((source) => (
            <li key={source.name}>
              <a href={source.url} target="_blank" rel="noreferrer">
                {
                  {
                    officers: "Amatpersonas",
                    members: "Dalībnieki",
                    stockholders: "Akcionāri",
                    beneficial_owners: "Patiesie labuma guvēji",
                  }[source.name]
                }
                <ArrowUpRight size={12} />
              </a>
              <span>{date(source.observed_at)}</span>
            </li>
          ))}
        </ul>
      </details>
    </main>
  );
}
