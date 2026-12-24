import Link from "next/link";
import {
  industryDisplayRows,
  type IndustryCompany,
  type IndustryComparison,
  type IndustrySort,
} from "../../lib/industry-comparison";
import { number } from "../../lib/format";
import { comparisonUrl } from "../../lib/comparison";
import { classes, LinkText } from "@design/competitor-comparison";
import type { IndustryQuery } from "./use-industry-comparison";

const columns: { key: IndustrySort; label: string }[] = [
  { key: "turnover", label: "Apgrozījums, EUR" },
  { key: "profit_after_tax", label: "Peļņa pēc nodokļa, EUR" },
  { key: "margin", label: "Peļņas marža" },
  { key: "employees", label: "Darbinieki" },
];
/** The sortable columns plus rank, company name and the compare link. */
const COLUMN_COUNT = columns.length + 3;

type SortOrder = Pick<IndustryQuery, "sort" | "direction">;

/** The industry ranking, with this company kept at its actual place. */
export function CompetitorTable({
  id,
  result,
  order,
  busy,
  onSort,
}: {
  id: string;
  result: IndustryComparison | null;
  order: SortOrder;
  busy: boolean;
  onSort: (order: SortOrder) => void;
}) {
  const rows = result ? industryDisplayRows(result) : [];
  return (
    <table className={classes.table} aria-label="Uzņēmumu salīdzinājums">
      <thead>
        <tr>
          <th scope="col" className={classes.rank}>
            Vieta
          </th>
          <th scope="col" className={classes.company}>
            Uzņēmums
          </th>
          {columns.map((column) => (
            <SortableHeader
              key={column.key}
              column={column}
              order={order}
              busy={busy}
              onSort={onSort}
            />
          ))}
          <th scope="col">
            <span className="sr-only">Salīdzināt</span>
          </th>
        </tr>
      </thead>
      <tbody>
        {rows.map((row) =>
          row.kind === "gap" ? (
            <SkippedRanks
              key={`gap-${row.from}-${row.to}`}
              from={row.from}
              to={row.to}
            />
          ) : (
            <CompetitorRow
              key={row.company.registration_number}
              company={row.company}
              id={id}
            />
          ),
        )}
      </tbody>
    </table>
  );
}

function SortableHeader({
  column,
  order,
  busy,
  onSort,
}: {
  column: (typeof columns)[number];
  order: SortOrder;
  busy: boolean;
  onSort: (order: SortOrder) => void;
}) {
  const sorted = order.sort === column.key;
  const descending = order.direction === "desc";
  return (
    <th
      scope="col"
      className={classes.number}
      aria-sort={sorted ? (descending ? "descending" : "ascending") : "none"}
    >
      <button
        type="button"
        className={classes.sort}
        disabled={busy}
        onClick={() =>
          onSort({
            sort: column.key,
            direction: sorted && descending ? "asc" : "desc",
          })
        }
      >
        {column.label}
        <span aria-hidden="true">
          {sorted ? (descending ? "↓" : "↑") : "↕"}
        </span>
      </button>
    </th>
  );
}

/** Stands in for ranked companies between two shown rows that are not loaded yet. */
function SkippedRanks({ from, to }: { from: number; to: number }) {
  return (
    <tr className={classes.gap}>
      <td colSpan={COLUMN_COUNT}>
        {from === to ? `${number(from)}.` : `${number(from)}.–${number(to)}.`}{" "}
        vieta · vēl {number(to - from + 1)}{" "}
        {from === to ? "uzņēmums" : "uzņēmumi"}
      </td>
    </tr>
  );
}

function CompetitorRow({
  company,
  id,
}: {
  company: IndustryCompany;
  /** The company whose page this is. */
  id: string;
}) {
  const own = company.registration_number === id;
  return (
    <tr data-own={own || undefined}>
      <td className={classes.rank}>
        {company.rank != null ? `${number(company.rank)}.` : "—"}
      </td>
      <th scope="row" className={classes.company}>
        <Link href={`/company/${company.registration_number}`}>
          {company.name}
        </Link>
        {own && (
          <small>
            Šis uzņēmums
            {company.rank == null ? " · nav atlasē" : ""}
          </small>
        )}
      </th>
      <td className={classes.number} data-label="Apgrozījums">
        {number(company.turnover)}
      </td>
      <td
        className={
          (company.profit_after_tax ?? 0) < 0
            ? classes.negativeNumber
            : classes.number
        }
        data-label="Peļņa"
      >
        {number(company.profit_after_tax)}
      </td>
      <td className={classes.number} data-label="Marža">
        {company.margin != null ? `${number(company.margin, 1)}%` : "—"}
      </td>
      <td className={classes.number} data-label="Darbinieki">
        {number(company.employees)}
      </td>
      <td className={classes.number}>
        {!own && (
          <Link
            className={classes.compare}
            href={comparisonUrl(id, company.registration_number)}
            aria-label={`Salīdzināt ar ${company.name}`}
          >
            <LinkText>Salīdzināt</LinkText>
          </Link>
        )}
      </td>
    </tr>
  );
}
