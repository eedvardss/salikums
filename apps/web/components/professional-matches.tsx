"use client";
import { useState } from "react";
import Link from "next/link";
import { ArrowUpRight } from "lucide-react";
import {
  professionalKinds,
  type ProfessionalMatch,
  type DataPage,
} from "@/lib/professional";

export default function ProfessionalMatches({
  reference,
  initial,
}: {
  reference: string;
  initial: DataPage<ProfessionalMatch>;
}) {
  const [page, setPage] = useState(initial);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(false);
  if (!page.total) return null;
  async function more() {
    if (loading) return;
    setLoading(true);
    setError(false);
    try {
      const response = await fetch(
        `/api/v1/people/${encodeURIComponent(reference)}/professional-matches?offset=${page.items.length}`,
      );
      if (!response.ok) throw new Error();
      const next: DataPage<ProfessionalMatch> = await response.json();
      setPage((current) => ({
        ...next,
        items: [
          ...current.items,
          ...next.items.filter(
            (item) =>
              !current.items.some(
                (existing) => existing.reference === item.reference,
              ),
          ),
        ],
      }));
    } catch {
      setError(true);
    } finally {
      setLoading(false);
    }
  }
  return (
    <section
      className="professional-matches"
      aria-labelledby="professional-matches-heading"
    >
      <h2 id="professional-matches-heading">
        Profesionālie ieraksti{" "}
        <span className="professional-matches-count">{page.total}</span>
      </h2>
      <ul className="person-candidate-list">
        {page.items.map((item) => (
          <li key={item.reference}>
            <Link href={`/professional/${encodeURIComponent(item.reference)}`}>
              <span>
                <strong>
                  {professionalKinds[item.kind]} · {item.source_id}
                </strong>
                <small>
                  {item.companies.map((company) => company.name).join(" · ")}
                  {item.shared_company_count > item.companies.length
                    ? ` · +${item.shared_company_count - item.companies.length}`
                    : ""}
                </small>
              </span>
              <ArrowUpRight size={14} />
            </Link>
          </li>
        ))}
      </ul>
      <p className="professional-match-explanation">
        Sakritība pēc vārda un uzņēmuma; personas identitāte nav apstiprināta.
      </p>
      {error && (
        <p role="alert" className="person-load-error">
          Neizdevās ielādēt ierakstus.
        </p>
      )}
      {page.items.length < page.total && (
        <button className="person-load-more" disabled={loading} onClick={more}>
          {loading ? "Ielādē…" : error ? "Mēģināt vēlreiz" : "Vēl ieraksti"}
        </button>
      )}
    </section>
  );
}
