"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { ArrowUpRight, Search } from "lucide-react";
import { date, number } from "@/lib/format";
import type { ProcurementCompany } from "@/lib/procurement";
import Select from "./select";
import ScrollResults from "./scroll-results";
import styles from "./opportunities.module.css";
import ProjectsHeader from "./projects-header";
import projectStyles from "./projects.module.css";

type Plan = {
  id: string;
  subject: string;
  planned_on: string | null;
  date_state: "upcoming" | "date_passed" | "undated";
  procedure: string | null;
  legal_framework: string | null;
  project_number: string;
  project: {
    id: string;
    name: string;
    recipient: ProcurementCompany | null;
  } | null;
  source_url: string;
  source_row: number;
  match_reason: string | null;
};
type Results = {
  items: Plan[];
  total: number;
  offset: number;
  limit: number;
  has_more: boolean;
  snapshot_at: string;
  source_modified_at: string | null;
  source_url: string;
  coverage_note: string;
  license_id: string;
  as_of: string;
};
const periods = [
  { value: "upcoming", label: "Turpmāk plānotie" },
  { value: "all", label: "Visi plāna ieraksti" },
  { value: "undated", label: "Bez datuma" },
];
const maximumOffset = 10_000;
function parse(query: string) {
  const p = new URLSearchParams(query);
  return {
    q: (p.get("q") || "").slice(0, 200),
    period: periods.some((v) => v.value === p.get("period"))
      ? p.get("period")!
      : "upcoming",
    company: /^[0-9]{11}$/.test(p.get("company") || "")
      ? p.get("company")!
      : "",
    project: /^[a-f0-9]{24}$/.test(p.get("project") || "")
      ? p.get("project")!
      : "",
  };
}
function queryFor(values: ReturnType<typeof parse>) {
  const p = new URLSearchParams();
  if (values.q.trim()) p.set("q", values.q.trim());
  if (values.period !== "upcoming") p.set("period", values.period);
  if (values.company) p.set("company", values.company);
  if (values.project) p.set("project", values.project);
  return p.toString();
}
function PlanRow({ item }: { item: Plan }) {
  return (
    <li className={styles.row}>
      <div className={styles.main}>
        <strong className={styles.title}>{item.subject}</strong>
        <div className={styles.metadata}>
          {item.project ? (
            <Link href={`/projects/${item.project.id}`}>
              {item.project.name || item.project_number}
            </Link>
          ) : (
            <span>{item.project_number}</span>
          )}
          {item.project?.recipient && (
            <Link
              href={`/company/${item.project.recipient.registration_number}`}
            >
              {item.project.recipient.name}
            </Link>
          )}
        </div>
        {item.match_reason && (
          <p className={styles.match}>{item.match_reason}</p>
        )}
        <details className={styles.details}>
          <summary>Plāna detaļas</summary>
          <dl>
            <div>
              <dt>Procedūra</dt>
              <dd>{item.procedure || "Nav norādīta"}</dd>
            </div>
            <div>
              <dt>Regulējums</dt>
              <dd>{item.legal_framework || "Nav norādīts"}</dd>
            </div>
            <div>
              <dt>Projekta numurs</dt>
              <dd>{item.project_number}</dd>
            </div>
            <div>
              <dt>Avota ieraksts</dt>
              <dd>{item.source_row}. datu ieraksts CSV failā</dd>
            </div>
          </dl>
          <a href={item.source_url} target="_blank" rel="noreferrer">
            CFLA avots ↗
          </a>
        </details>
      </div>
      <div className={styles.timing}>
        <strong>
          {item.planned_on ? date(item.planned_on) : "Nav datuma"}
        </strong>
        <span>
          {item.date_state === "date_passed"
            ? "Plānotais datums pagājis"
            : "Plānots izsludināt"}
        </span>
      </div>
    </li>
  );
}

export default function OpportunitiesSearch() {
  const searchParams = useSearchParams();
  const rawQuery = searchParams.toString();
  const selection = parse(rawQuery);
  const selectionQuery = queryFor(selection);
  const [q, setQ] = useState(selection.q);
  const [data, setData] = useState<Results | null>(null);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");
  const [resolved, setResolved] = useState<string | null>(null);
  const draft = useRef(q);
  const written = useRef(rawQuery);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const request = useRef<AbortController | null>(null);
  const inFlight = useRef(false);
  const stale = resolved !== selectionQuery;
  const pending = q.trim() !== selection.q.trim();
  useEffect(() => {
    if (rawQuery === written.current) return;
    if (timer.current) clearTimeout(timer.current);
    written.current = rawQuery;
    const next = parse(rawQuery);
    draft.current = next.q;
    setQ(next.q);
  }, [rawQuery]);
  useEffect(
    () => () => {
      if (timer.current) clearTimeout(timer.current);
    },
    [],
  );
  const fetchPage = useCallback(
    async (offset: number, append: boolean) => {
      if (inFlight.current) return;
      const abort = new AbortController();
      request.current = abort;
      inFlight.current = true;
      setBusy(true);
      setError("");
      const p = new URLSearchParams(selectionQuery);
      p.set("limit", "20");
      p.set("offset", String(offset));
      try {
        const response = await fetch("/api/v1/opportunities?" + p, {
          signal: abort.signal,
        });
        if (!response.ok) throw Error("Neizdevās ielādēt iepirkumu plānu.");
        const page: Results = await response.json();
        if (abort.signal.aborted || request.current !== abort) return;
        if (append && !page.items.length && page.has_more)
          throw Error("Avota kopijā nākamie ieraksti nav pieejami.");
        setData((previous) => {
          const items = append && previous ? [...previous.items] : [];
          const seen = new Set(items.map((item) => item.id));
          for (const item of page.items) {
            if (!seen.has(item.id)) {
              items.push(item);
              seen.add(item.id);
            }
          }
          return { ...page, items };
        });
        setResolved(selectionQuery);
      } catch {
        if (!abort.signal.aborted && request.current === abort)
          setError("Neizdevās ielādēt iepirkumu plānu.");
      } finally {
        if (!abort.signal.aborted && request.current === abort) {
          inFlight.current = false;
          setBusy(false);
        }
      }
    },
    [selectionQuery],
  );
  useEffect(() => {
    setResolved(null);
    void fetchPage(0, false);
    return () => {
      request.current?.abort();
      inFlight.current = false;
    };
  }, [selectionQuery, fetchPage]);
  function apply(values = { ...selection, q: draft.current }) {
    if (timer.current) clearTimeout(timer.current);
    const next = queryFor(values);
    if (next === new URLSearchParams(window.location.search).toString()) return;
    written.current = next;
    window.history.replaceState(
      null,
      "",
      "/projects/opportunities" + (next ? "?" + next : ""),
    );
  }
  const hasMore =
    !!data &&
    !stale &&
    !pending &&
    data.has_more &&
    data.offset + data.limit <= maximumOffset;
  const loadMore = useCallback(() => {
    if (inFlight.current || pending) return;
    if (error || hasMore) {
      const append = !stale && !!data;
      void fetchPage(append ? data.offset + data.limit : 0, append);
    }
  }, [pending, error, hasMore, stale, data, fetchPage]);
  return (
    <main id="main" className={`browse-page ${styles.page}`}>
      <ProjectsHeader view="business" />
      <div className="browse-controls" role="search">
        <div className="discovery-search">
          <Search size={18} />
          <input
            aria-label="Iepirkuma tēma, projekts vai saņēmējs"
            placeholder="Iepirkuma tēma, projekts vai saņēmējs"
            maxLength={200}
            value={q}
            onChange={(event) => {
              draft.current = event.target.value;
              setQ(event.target.value);
              if (timer.current) clearTimeout(timer.current);
              timer.current = setTimeout(() => apply(), 350);
            }}
          />
        </div>
        <Select
          label="Plānoto iepirkumu periods"
          value={selection.period}
          options={periods}
          onValueChange={(period) =>
            apply({ ...selection, q: draft.current, period })
          }
        />
      </div>
      <div className={projectStyles.businessContext}>
        <p>Plānotais izsludināšanas datums nav piedāvājumu termiņš.</p>
        <div className={projectStyles.resources}>
          <a
            href="https://www.cfla.gov.lv/lv/2021-2027-programmas"
            target="_blank"
            rel="noreferrer"
          >
            Finansējuma konkursi CFLA{" "}
            <ArrowUpRight size={14} aria-hidden="true" />
          </a>
          <Link
            href={`/procurement${selection.company ? `?company=${selection.company}` : ""}`}
          >
            Līgumu dokumenti →
          </Link>
        </div>
      </div>
      {(selection.company || selection.project) && (
        <div className={styles.context}>
          {selection.company && (
            <span>
              Uzņēmuma{" "}
              <Link href={`/company/${selection.company}`}>
                {selection.company}
              </Link>{" "}
              projekti; saņēmēja vai partnera loma.
            </span>
          )}
          {selection.project && (
            <Link href={`/projects/${selection.project}`}>
              Izvēlētais projekts
            </Link>
          )}
          <button
            type="button"
            className="quiet-toggle"
            onClick={() =>
              apply({
                ...selection,
                q: draft.current,
                company: "",
                project: "",
              })
            }
          >
            Visi projekti
          </button>
          <span>Šī saite nenozīmē piegādātāja atbilstību konkursam.</span>
        </div>
      )}
      <div className={styles.toolbar}>
        <p role="status">
          {(stale || pending) && busy
            ? "Meklē plāna ierakstus…"
            : !stale && data
              ? `${number(data.total)} plāna ieraksti · ielādēti ${number(data.items.length)}`
              : ""}
        </p>
        {(q ||
          selection.company ||
          selection.project ||
          selection.period !== "upcoming") && (
          <button
            className="quiet-toggle"
            onClick={() => {
              draft.current = "";
              setQ("");
              apply({ q: "", period: "upcoming", company: "", project: "" });
            }}
          >
            Notīrīt
          </button>
        )}
      </div>
      <ScrollResults
        label="Plānoto iepirkumu rezultāti"
        initialLoading={!data}
        resetKey={selectionQuery}
        hasMore={hasMore}
        loading={busy}
        error={error}
        onLoadMore={loadMore}
        className={styles.scroll}
      >
        <div
          style={{ visibility: stale || pending ? "hidden" : undefined }}
          aria-hidden={stale || pending || undefined}
          inert={stale || pending || undefined}
        >
          {data &&
            (data.items.length ? (
              <ul className={styles.list}>
                {data.items.map((item) => (
                  <PlanRow item={item} key={item.id} />
                ))}
              </ul>
            ) : (
              <p className={styles.empty}>
                Šajā atlasē plāna ierakstu nav. Izmēģini citu tēmu vai periodu.
              </p>
            ))}
          {data?.has_more && data.offset + data.limit > maximumOffset && (
            <p className={styles.empty}>
              Sašaurini meklējumu, lai apskatītu pārējos ierakstus.
            </p>
          )}
        </div>
      </ScrollResults>
      <details className={styles.sources}>
        <summary>Par plānu un avotiem</summary>
        <p>
          {data?.coverage_note ||
            "Šeit ir plānotie iepirkumi, nevis pārbaudīti atvērti konkursi. Plānā nav iepirkuma budžeta."}
        </p>
        {data && (
          <p>
            Vietējā kopija: {date(data.snapshot_at)} · CFLA 2021–2027 ·{" "}
            {data.license_id}.{" "}
            <a href={data.source_url} target="_blank" rel="noreferrer">
              Oficiālais plāns ↗
            </a>
          </p>
        )}
      </details>
    </main>
  );
}
