"use client";

import Link from "next/link";
import { useCallback } from "react";
import { Search } from "lucide-react";
import { date, number, plural } from "@/lib/format";
import type { TenderResults } from "@/lib/procurement";
import ProcurementHeader from "./procurement-header";
import ScrollResults from "./scroll-results";
import Select from "./select";
import TenderRow from "./tender-row";
import styles from "./open-tenders.module.css";
import { usePagedResults } from "./use-paged-results";
import { useUrlFilters } from "./use-url-filters";

const maximumOffset = 10_000;

function parse(query: string) {
  const p = new URLSearchParams(query);
  const cpv = p.get("cpv") || "";
  const buyer = p.get("buyer") || "";
  return {
    q: (p.get("q") || "").slice(0, 200),
    cpv: /^[0-9]{2}$/.test(cpv) ? cpv : "",
    buyer: /^[0-9]{11}$/.test(buyer) ? buyer : "",
  };
}
function serialize(values: ReturnType<typeof parse>) {
  const p = new URLSearchParams();
  if (values.q.trim()) p.set("q", values.q.trim());
  if (values.cpv) p.set("cpv", values.cpv);
  if (values.buyer) p.set("buyer", values.buyer);
  return p.toString();
}

/** Currently open EIS and IUB procedures, nearest deadline first. */
export default function OpenTenders() {
  const { selection, q, pending, edit, apply, reset } = useUrlFilters({
    path: "/procurement/tenders",
    parse,
    serialize,
  });
  const selectionQuery = serialize(selection);
  const paged = usePagedResults<TenderResults>({
    endpoint: "/api/v1/procurement/tenders",
    query: selectionQuery,
    maxOffset: maximumOffset,
    errorMessage: "Atvērtos konkursus neizdevās ielādēt.",
  });
  const { data, busy, error, stale, capped } = paged;
  const hasMore = !pending && paged.hasMore;
  const loadMore = useCallback(() => {
    if (!pending) paged.loadMore();
  }, [pending, paged.loadMore]);
  const cpvOptions = [
    { value: "all", label: "Visas CPV jomas" },
    ...(data?.cpv_options || []).map((option) => ({
      value: option.value,
      label: `${option.label || `CPV ${option.value}`} · ${number(option.total)}`,
      triggerLabel: option.label || `CPV ${option.value}`,
    })),
  ];
  if (selection.cpv && !cpvOptions.some((o) => o.value === selection.cpv))
    cpvOptions.push({
      value: selection.cpv,
      label: `CPV ${selection.cpv}`,
      triggerLabel: `CPV ${selection.cpv}`,
    });
  const buyerName =
    data?.buyer?.name ||
    data?.items.find(
      (item) => item.buyer.registration_number === selection.buyer,
    )?.buyer.name;
  return (
    <main id="main" className={`browse-page ${styles.page}`}>
      <ProcurementHeader view="tenders" />
      <div className="browse-controls" role="search">
        <div className="discovery-search">
          <Search size={18} />
          <input
            aria-label="Meklēt atvērtos konkursus"
            placeholder="Iepirkums, pasūtītājs vai iepirkuma numurs"
            maxLength={200}
            value={q}
            onChange={(event) => edit(event.target.value)}
          />
        </div>
        <Select
          label="CPV joma"
          value={selection.cpv || "all"}
          options={cpvOptions}
          onValueChange={(value) =>
            apply({ cpv: value === "all" ? "" : value })
          }
        />
      </div>
      {selection.buyer && (
        <div className={styles.context}>
          <span>
            Pasūtītājs:{" "}
            <Link href={`/company/${selection.buyer}`}>
              {buyerName || selection.buyer}
            </Link>
          </span>
          <button
            type="button"
            className="quiet-toggle"
            onClick={() => apply({ buyer: "" })}
          >
            Visi pasūtītāji
          </button>
        </div>
      )}
      <div className={styles.toolbar}>
        <p role="status">
          {(stale || pending) && busy
            ? "Meklē atvērtos konkursus…"
            : !stale && data?.available
              ? `${number(data.total)} ${plural(data.total, "atvērts konkurss", "atvērti konkursi")} · ielādēti ${number(data.items.length)}`
              : ""}
        </p>
        {(q || selection.cpv || selection.buyer) && (
          <button
            className="quiet-toggle"
            onClick={() => reset({ q: "", cpv: "", buyer: "" })}
          >
            Notīrīt
          </button>
        )}
      </div>
      <ScrollResults
        label="Atvērto konkursu rezultāti"
        initialLoading={!data}
        resetKey={selectionQuery}
        hasMore={hasMore}
        loading={busy}
        error={error}
        onLoadMore={loadMore}
      >
        <div
          style={{ visibility: stale || pending ? "hidden" : undefined }}
          aria-hidden={stale || pending || undefined}
          inert={stale || pending || undefined}
        >
          {data && !data.available && (
            <p className={styles.empty}>
              Atvērto konkursu dati vēl nav importēti.
            </p>
          )}
          {data?.available &&
            (data.items.length ? (
              <ul className={styles.list}>
                {data.items.map((item) => (
                  <TenderRow
                    key={item.id}
                    item={item}
                    showBuyer={!selection.buyer}
                  />
                ))}
              </ul>
            ) : (
              <p className={styles.empty}>
                Šajā atlasē atvērtu konkursu nav. Izmēģini citu jomu vai
                meklējumu.
              </p>
            ))}
          {capped && (
            <p className={styles.empty}>
              Sašaurini meklējumu, lai apskatītu pārējos konkursus.
            </p>
          )}
        </div>
      </ScrollResults>
      <details className={styles.sources}>
        <summary>Par datiem un avotiem</summary>
        <p>
          {data?.coverage_note ||
            "Atvērtie konkursi no EIS un IUB atvērtajiem datiem."}
        </p>
        {data?.sources.length ? (
          <ul>
            {data.sources
              .filter((s) => s.key !== "eis_openings")
              .map((source) => (
                <li key={source.key}>
                  <a href={source.dataset_url} target="_blank" rel="noreferrer">
                    {source.title}
                  </a>{" "}
                  · {source.publisher} · {source.licence} · kopija{" "}
                  {date(source.acquired_at)}
                </li>
              ))}
          </ul>
        ) : null}
        <p>
          <Link href="/projects/opportunities">Plānotie iepirkumi (CFLA)</Link>{" "}
          · <Link href="/sources">Visi datu avoti</Link>
        </p>
      </details>
    </main>
  );
}
