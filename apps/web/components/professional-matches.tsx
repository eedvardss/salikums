"use client";
import { useRef, useState } from "react";
import Link from "next/link";
import { ArrowUpRight } from "lucide-react";
import ScrollResults from "./scroll-results";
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
  const pending = useRef(false);
  const nextOffset = useRef(initial.offset + initial.items.length);
  if (!page.total) return null;
  async function more() {
    const offset = nextOffset.current;
    if (pending.current || offset >= 10000 || offset >= page.total) return;
    pending.current = true;
    setLoading(true);
    setError(false);
    try {
      const response = await fetch(
        `/api/v1/people/${encodeURIComponent(reference)}/professional-matches?offset=${offset}`,
      );
      if (!response.ok) throw new Error();
      const next: DataPage<ProfessionalMatch> = await response.json();
      if (next.items.length === 0 && next.total > offset) throw new Error();
      nextOffset.current = offset + next.items.length;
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
      pending.current = false;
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
      <ScrollResults
        label="Saistītie profesionālie ieraksti"
        hasMore={nextOffset.current < page.total && nextOffset.current < 10000}
        loading={loading}
        error={error ? "Neizdevās ielādēt ierakstus." : ""}
        onLoadMore={more}
        resetKey={reference}
      >
        <ul className="person-candidate-list">
          {page.items.map((item) => (
            <li key={item.reference}>
              <Link
                href={`/professional/${encodeURIComponent(item.reference)}`}
              >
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
      </ScrollResults>
      <p className="professional-match-explanation">
        Sakritība pēc vārda un uzņēmuma; personas identitāte nav apstiprināta.
      </p>
      {nextOffset.current >= 10000 && nextOffset.current < page.total && (
        <p className="source-note">
          Precizē meklējumu <Link href="/people">personu meklēšanā</Link>.
        </p>
      )}
    </section>
  );
}
