import type { ReactNode } from "react";
import Link from "next/link";
import table from "../workbench/table.module.css";

export type CompanyRow = {
  id: string;
  name: string;
  /** Before the name, such as the rank. */
  lead?: ReactNode;
  /** Beside the name where there is room. */
  detail?: ReactNode;
  value: ReactNode;
};

/** Companies as rows the arrow keys walk through, each opening its profile. */
export default function CompanyTable({
  caption,
  headings,
  rows,
  rowProps,
}: {
  caption: ReactNode;
  headings: { lead?: string; detail: string; value: string };
  rows: CompanyRow[];
  rowProps: (index: number) => object;
}) {
  return (
    <table className={table.table}>
      <caption>{caption}</caption>
      <thead>
        <tr>
          {headings.lead && <th scope="col">{headings.lead}</th>}
          <th scope="col">Uzņēmums</th>
          <th scope="col" className={table.wide}>
            {headings.detail}
          </th>
          <th scope="col" className={table.number}>
            {headings.value}
          </th>
        </tr>
      </thead>
      <tbody>
        {rows.map((row, index) => (
          <tr key={row.id} {...rowProps(index)}>
            {headings.lead && <td className={table.quiet}>{row.lead}</td>}
            <th scope="row">
              <Link href={`/company/${row.id}`}>{row.name}</Link>
            </th>
            <td className={`${table.quiet} ${table.wide}`}>{row.detail}</td>
            <td className={table.number}>{row.value}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
