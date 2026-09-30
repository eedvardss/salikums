"use client";

import { useRef, useState, type ReactNode } from "react";
import Link from "next/link";
import { ArrowLeft, ArrowUpRight, ChevronDown, Info } from "lucide-react";
import { date } from "@/lib/format";
import ScrollResults from "./scroll-results";
import {
  professionalKinds,
  professionalIdLabel,
  type ProfessionalOverview,
  type ProfessionalSource,
} from "@/lib/professional";

type Section = "credentials" | "affiliations" | "status_history";
function period(start: string | null, end: string | null) {
  if (start && end) return `${date(start)}–${date(end)}`;
  if (start) return `No ${date(start)}`;
  return end ? `Līdz ${date(end)}` : "";
}

export default function ProfessionalProfile({
  data,
  searchQuery,
}: {
  data: ProfessionalOverview;
  searchQuery: string;
}) {
  const [detail, setDetail] = useState(data);
  const [loading, setLoading] = useState<Section | null>(null);
  const [errors, setErrors] = useState<Partial<Record<Section, string>>>({});
  const pending = useRef(false);
  const nextOffsets = useRef<Record<Section, number>>({
    credentials: data.credentials.offset + data.credentials.items.length,
    affiliations: data.affiliations.offset + data.affiliations.items.length,
    status_history:
      data.status_history.offset + data.status_history.items.length,
  });
  const profile = detail.profile;
  const sourcePage = profile.source_url.split("/resource/")[0];
  const sourceMap = new Map<
    string,
    { source: ProfessionalSource; label: string }
  >();
  for (const [label, items] of [
    ["Reģistrs un kvalifikācija", [profile, ...detail.credentials.items]],
    ["Profesionālā darbība", detail.affiliations.items],
    ["Statusa vēsture", detail.status_history.items],
  ] as const) {
    for (const source of items) {
      if (!sourceMap.has(source.source_url))
        sourceMap.set(source.source_url, { source, label });
    }
  }
  const sources = [...sourceMap.values()];
  async function more(section: Section) {
    const offset = nextOffsets.current[section];
    if (pending.current || offset >= 10000 || offset >= detail[section].total)
      return;
    pending.current = true;
    setLoading(section);
    setErrors((current) => ({ ...current, [section]: "" }));
    const parameter = {
      credentials: "credential_offset",
      affiliations: "affiliation_offset",
      status_history: "history_offset",
    }[section];
    try {
      const response = await fetch(
        `/api/v1/professionals/${encodeURIComponent(profile.reference)}?limit=20&${parameter}=${offset}`,
      );
      if (!response.ok) throw new Error();
      const next: ProfessionalOverview = await response.json();
      if (next[section].items.length === 0 && next[section].total > offset)
        throw new Error();
      nextOffsets.current[section] = offset + next[section].items.length;
      setDetail((current) => ({
        ...current,
        [section]: {
          ...next[section],
          items: [
            ...current[section].items,
            ...next[section].items.filter(
              (item) =>
                !current[section].items.some(
                  (existing) => existing.id === item.id,
                ),
            ),
          ],
        },
      }));
    } catch {
      setErrors((current) => ({
        ...current,
        [section]: "Neizdevās ielādēt ierakstus.",
      }));
    } finally {
      pending.current = false;
      setLoading(null);
    }
  }
  function results(section: Section, label: string, children: ReactNode) {
    const page = detail[section];
    const offset = nextOffsets.current[section];
    return (
      <>
        <ScrollResults
          label={label}
          hasMore={offset < page.total && offset < 10000}
          loading={loading !== null}
          error={errors[section] || ""}
          onLoadMore={() => more(section)}
          resetKey={profile.reference}
        >
          {children}
        </ScrollResults>
        {offset >= 10000 && offset < page.total && (
          <p className="source-note">
            Pilns saraksts pieejams{" "}
            <a href={sourcePage} target="_blank" rel="noreferrer">
              datu avotā
            </a>
            .
          </p>
        )}
      </>
    );
  }
  return (
    <main id="main" className="profile person-profile professional-profile">
      <nav className="profile-breadcrumb" aria-label="Atpakaļ">
        <Link
          href={`/people${searchQuery ? `?q=${encodeURIComponent(searchQuery)}` : ""}`}
        >
          <ArrowLeft size={15} />
          Personu meklēšana
        </Link>
        <a href={sourcePage} target="_blank" rel="noreferrer">
          Datu avots
          <ArrowUpRight size={13} />
        </a>
      </nav>
      <section className="person-heading">
        <p className="eyebrow">{professionalKinds[profile.kind]}</p>
        <h1>{profile.name}</h1>
        <div className="professional-meta">
          <span>
            {professionalIdLabel(profile.kind)} {profile.source_id}
          </span>
          {profile.status && (
            <span
              className={
                profile.status.toLocaleLowerCase("lv") === "aktīvs"
                  ? "professional-active"
                  : ""
              }
            >
              {profile.status}
            </span>
          )}
          {profile.issued_on && (
            <span>
              {profile.kind === "construction_inspector"
                ? "Reģistrēts"
                : "Izsniegts"}{" "}
              {date(profile.issued_on)}
              {profile.ended_on ? `–${date(profile.ended_on)}` : ""}
            </span>
          )}
        </div>
      </section>
      {detail.credentials.total > 0 && (
        <section
          className="professional-section"
          aria-labelledby="qualification-title"
        >
          <h2 id="qualification-title">Kvalifikācija</h2>
          {results(
            "credentials",
            "Kvalifikācijas ieraksti",
            <ul className="professional-record-list">
              {detail.credentials.items.map((item) => (
                <li key={item.id}>
                  <div>
                    <h3>{item.scope || "Sertifikāts"}</h3>
                    {item.issuer_name && <p>{item.issuer_name}</p>}
                  </div>
                  <div className="professional-record-meta">
                    {item.status && <span>{item.status}</span>}
                    {!profile.status && item.certificate_status && (
                      <span>Sertifikāts: {item.certificate_status}</span>
                    )}
                    {item.scope_number && profile.kind === "surveyor" && (
                      <span>Sertifikāts {item.scope_number}</span>
                    )}
                    {item.issued_on && <span>{date(item.issued_on)}</span>}
                    {item.valid_until && (
                      <span>Derīgs līdz {date(item.valid_until)}</span>
                    )}
                  </div>
                </li>
              ))}
            </ul>,
          )}
        </section>
      )}
      {detail.affiliations.total > 0 && (
        <section
          className="professional-section"
          aria-labelledby="employment-title"
        >
          <h2 id="employment-title">Profesionālā darbība</h2>
          {results(
            "affiliations",
            "Profesionālās darbības ieraksti",
            <ul className="professional-record-list">
              {detail.affiliations.items.map((item) => {
                const employerDetails = [
                  profile.kind === "responsible_accountant" &&
                  item.employer_registration_number === profile.source_id
                    ? null
                    : item.employer_registration_number,
                  item.employer_country !== "LV" ? item.employer_country : null,
                ]
                  .filter(Boolean)
                  .join(" · ");
                return (
                  <li key={item.id}>
                    <div>
                      <h3>
                        {item.company_available &&
                        item.company_registration_number ? (
                          <Link
                            href={`/company/${item.company_registration_number}`}
                          >
                            {item.employer_name}
                            <ArrowUpRight size={13} />
                          </Link>
                        ) : (
                          item.employer_name
                        )}
                      </h3>
                      {employerDetails && <p>{employerDetails}</p>}
                      {item.scope && <p>{item.scope}</p>}
                    </div>
                    <div className="professional-record-meta">
                      <span>{period(item.started_on, item.ended_on)}</span>
                    </div>
                  </li>
                );
              })}
            </ul>,
          )}
        </section>
      )}
      {detail.status_history.total > 0 && (
        <details className="disclosure professional-history">
          <summary>
            <div>
              <h2>
                Statusa vēsture{" "}
                <span className="count-badge">
                  {detail.status_history.total}
                </span>
              </h2>
            </div>
            <ChevronDown size={20} />
          </summary>
          <div className="disclosure-content">
            {results(
              "status_history",
              "Profesionālā statusa vēsture",
              <ul className="professional-record-list">
                {detail.status_history.items.map((item) => (
                  <li key={item.id}>
                    <div>
                      <h3>{item.status || "Statusa ieraksts"}</h3>
                      {item.scope && <p>{item.scope}</p>}
                    </div>
                    <div className="professional-record-meta">
                      <span>{date(item.changed_on || item.decision_on)}</span>
                    </div>
                  </li>
                ))}
              </ul>,
            )}
          </div>
        </details>
      )}
      <details className="statement-info person-source-info">
        <summary>
          <Info size={13} />
          Datu avoti un aktualitāte
        </summary>
        {sources.map(({ source, label }) => (
          <p key={source.source_url}>
            <a
              href={source.source_url.split("/resource/")[0]}
              target="_blank"
              rel="noreferrer"
            >
              {label}
              <ArrowUpRight size={12} />
            </a>
            {" · "}
            Kopija iegūta {date(source.acquired_at)}
            {source.source_updated_at
              ? ` · atjaunota ${date(source.source_updated_at)}`
              : ""}
          </p>
        ))}
        <p>
          Pārskats attiecas uz šo profesionālā reģistra ierakstu. Vienāda vārda
          personas un dažādi sertifikāti netiek automātiski apvienoti.
        </p>
      </details>
    </main>
  );
}
