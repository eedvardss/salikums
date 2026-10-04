"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { ArrowUpRight } from "lucide-react";
import Select from "./select";
import { date, money, number, reportLabel } from "@/lib/format";
import type { BeforeAfter } from "@/lib/company-events";
import styles from "./public-money.module.css";

export default function CompanyBeforeAfter({
  company,
  reportType,
  currency,
}: {
  company: string;
  reportType: string;
  currency: string;
}) {
  const [data, setData] = useState<BeforeAfter | null>(null);
  const [event, setEvent] = useState("");
  const [manual, setManual] = useState(false);
  const [year, setYear] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);
  const supported = currency === "EUR" || currency === "LVL";
  useEffect(() => {
    if (!supported || (manual && !year)) {
      setLoading(false);
      return;
    }
    const controller = new AbortController();
    const params = new URLSearchParams({ report_type: reportType, currency });
    if (manual) params.set("reference_year", year);
    else if (event) params.set("event", event);
    setLoading(true);
    setError("");
    fetch(`/api/v1/companies/${company}/before-after?${params}`, {
      signal: controller.signal,
    })
      .then(async (response) => {
        if (!response.ok) throw Error("Salīdzinājumu neizdevās ielādēt.");
        return response.json() as Promise<BeforeAfter>;
      })
      .then((result) => {
        if (!controller.signal.aborted) setData(result);
      })
      .catch((reason) => {
        if (!controller.signal.aborted) setError(reason.message);
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [company, reportType, currency, event, manual, year, retry, supported]);
  if (!supported) return null;
  const matchesQuery =
    data?.company_number === company &&
    data.report_type === reportType &&
    data.currency === currency &&
    (manual
      ? !!year &&
        data.mode === "reference_year" &&
        data.reference_year === Number(year)
      : !event || data.event?.id === event);
  const current = matchesQuery ? data : null;
  const comparison =
    !loading && !error && !(manual && !year) ? current?.comparison : null;
  const selected = manual
    ? "manual"
    : event || current?.event?.id || "automatic";
  const selectedEvent = !manual && !loading && !error ? current?.event : null;
  const choices = [
    { value: "automatic", label: "Avota notikums" },
    ...(data?.events || []).map((item) => ({
      value: item.id,
      label: `${date(item.date)} · ${item.label}${item.title ? ` · ${item.title}` : ""}`,
      triggerLabel: `${date(item.date)} · ${item.label}`,
    })),
    { value: "manual", label: "Izvēlēties atskaites gadu" },
  ];
  return (
    <section
      className={styles.beforeAfter}
      aria-labelledby="before-after-title"
      aria-busy={loading}
    >
      <div className={styles.heading}>
        <h2 id="before-after-title">Pirms un pēc</h2>
        <div className={styles.controls}>
          <Select
            label="Salīdzinājuma notikums"
            value={selected}
            options={choices}
            onValueChange={(value) => {
              setManual(value === "manual");
              setEvent(
                value === "manual" || value === "automatic" ? "" : value,
              );
              setError("");
              setLoading(value !== "manual" || !!year);
            }}
          />
          {manual && (
            <Select
              label="Atskaites gads"
              value={year || "choose-year"}
              options={[
                { value: "choose-year", label: "Atskaites gads" },
                ...(data?.reference_years || []).map((value) => ({
                  value: String(value),
                  label: String(value),
                })),
              ]}
              onValueChange={(value) => {
                setYear(value === "choose-year" ? "" : value);
                setLoading(value !== "choose-year");
              }}
            />
          )}
        </div>
      </div>
      <div className={styles.eventCaption}>
        <span>
          {reportLabel(reportType)} · {currency}
        </span>
        {manual ? (
          <span>
            Izvēlēts atskaites gads; tas nav avotā reģistrēts notikums.
          </span>
        ) : selectedEvent ? (
          <>
            <span className={styles.eventTitle}>
              {selectedEvent.title || selectedEvent.label}
            </span>
            {selectedEvent.project_id && (
              <Link href={`/projects/${selectedEvent.project_id}`}>
                Projekts <ArrowUpRight size={12} />
              </Link>
            )}
            <a href={selectedEvent.source_url} target="_blank" rel="noreferrer">
              Notikuma avots <ArrowUpRight size={12} />
            </a>
          </>
        ) : (
          <span>
            Salīdzinājums ap datētu avota notikumu vai tavu atskaites gadu.
          </span>
        )}
      </div>
      <div className={styles.comparisonBody}>
        {loading ? (
          <p className={styles.inline} role="status">
            Meklējam salīdzināmus pārskatus…
          </p>
        ) : error ? (
          <p className={styles.inline} role="alert">
            {error}{" "}
            <button
              className="text-action"
              onClick={() => setRetry((value) => value + 1)}
            >
              Mēģināt vēlreiz
            </button>
          </p>
        ) : comparison ? (
          <div className={styles.tableScroll}>
            <table className={styles.comparisonTable}>
              <thead>
                <tr>
                  <th>Rādītājs</th>
                  <th>Pirms · {comparison.before.year}</th>
                  <th>Pēc · {comparison.after.year}</th>
                  <th>Izmaiņa</th>
                </tr>
              </thead>
              <tbody>
                {comparison.metrics.map((metric) => (
                  <tr key={metric.key}>
                    <th scope="row">{metric.label}</th>
                    <td>
                      {metric.key === "employees"
                        ? number(metric.before)
                        : money(metric.before, currency)}
                    </td>
                    <td>
                      {metric.key === "employees"
                        ? number(metric.after)
                        : money(metric.after, currency)}
                    </td>
                    <td>
                      {metric.delta == null ? (
                        "—"
                      ) : (
                        <>
                          {metric.delta > 0 ? "+" : ""}
                          {metric.key === "employees"
                            ? number(metric.delta)
                            : money(metric.delta, currency)}
                          {metric.change_percent != null && (
                            <small>
                              {metric.change_percent > 0 ? "+" : ""}
                              {number(metric.change_percent, 1)}%
                            </small>
                          )}
                        </>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className={styles.inline}>
            {manual && !year
              ? "Izvēlies atskaites gadu."
              : current?.unavailable_reason ||
                "Salīdzināmi pārskati nav pieejami."}
          </p>
        )}
      </div>
      <details className={styles.method}>
        <summary>Periodi un pamatojums</summary>
        {comparison && (
          <p>
            {reportLabel(comparison.before.type)} · {currency}. Pirms:{" "}
            {date(comparison.before.period_start)}–
            {date(comparison.before.period_end)}; pēc:{" "}
            {date(comparison.after.period_start)}–
            {date(comparison.after.period_end)}. Pārskati #
            {comparison.before.id} un #{comparison.after.id}.{" "}
            <a href={comparison.source_url} target="_blank" rel="noreferrer">
              UR pārskatu dati ↗
            </a>
          </p>
        )}
        <p>
          {current?.note ||
            "Salīdzinājums nepierāda notikuma ietekmi uz uzņēmuma rādītājiem."}
        </p>
        {current?.events_truncated && (
          <p>
            Notikumu izvēlnē redzama ierobežota avota ierakstu izlase.{" "}
            <Link href={`/projects?company=${company}`}>Projekti</Link> ·{" "}
            <Link href={`/procurement?company=${company}`}>
              Līgumu avota ieraksti
            </Link>
            .
          </p>
        )}
        <p>
          Projekta līdzfinansējums un līguma summa nav uzņēmuma ieņēmumi. Peļņas
          izmaiņai no nulles vai negatīvas bāzes procentu nepiešķiram.
        </p>
      </details>
    </section>
  );
}
