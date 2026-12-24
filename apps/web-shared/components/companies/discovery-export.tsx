"use client";
import { useEffect, useRef, useState } from "react";
import { Download } from "lucide-react";
import {
  attachmentName,
  companies,
  exportBlock,
  exportError,
  exportPath,
  exportProgress,
  lineFeeds,
} from "../../lib/discovery-export";
import styles from "@design/discovery-export.module.css";

type ExportState =
  | { kind: "idle" }
  | { kind: "running"; rows: number; total: number }
  | { kind: "done"; rows: number }
  | { kind: "blocked" | "error"; message: string };

class ExportFailure extends Error {}

/** Saves a downloaded file through a temporary object URL. */
function saveBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.append(link);
  link.click();
  link.remove();
  // Some browsers read the object URL after click() returns.
  setTimeout(() => URL.revokeObjectURL(url), 30000);
}

/**
 * Downloads the complete applied selection (all pages) as CSV, with progress
 * and the API's own refusal message. `query` is the applied URL state.
 */
export function useDiscoveryExport({
  query,
  total,
  limit,
  ready,
}: {
  query: string;
  total: number | null;
  limit?: number;
  /** False while filters are being edited or the count is out of date. */
  ready: boolean;
}) {
  const [state, setState] = useState<ExportState>({ kind: "idle" });
  const request = useRef<AbortController | null>(null);
  const running = state.kind === "running";
  const block = ready ? exportBlock(total, limit) : exportBlock(null);
  // A finished or refused attempt describes an earlier selection.
  useEffect(() => {
    if (!request.current) setState({ kind: "idle" });
  }, [query]);
  useEffect(() => () => request.current?.abort(), []);

  async function start() {
    if (running) return;
    if (block) {
      setState({ kind: "blocked", message: block });
      return;
    }
    const abort = new AbortController();
    request.current = abort;
    setState({ kind: "running", rows: 0, total: total || 0 });
    try {
      const response = await fetch(exportPath(query), {
        signal: abort.signal,
      });
      if (!response.ok)
        throw new ExportFailure(
          exportError(response.status, await response.json().catch(() => null)),
        );
      const header = Number(response.headers.get("X-Total-Count") ?? NaN);
      const known = Number.isFinite(header);
      const filename = attachmentName(
        response.headers.get("Content-Disposition"),
      );
      const reader = response.body?.getReader();
      if (!reader) throw new Error("No response body");
      const parts: BlobPart[] = [];
      let lines = 0;
      for (;;) {
        const { done, value } = await reader.read();
        if (done) break;
        parts.push(value);
        lines += lineFeeds(value);
        const rows = Math.max(lines - 1, 0);
        setState({
          kind: "running",
          rows: known ? Math.min(rows, header) : rows,
          total: known ? header : total || 0,
        });
      }
      // A dropped stream ends early; every company is at least one line.
      if (known && lines - 1 < header)
        throw new ExportFailure("CSV lejupielāde pārtrūka. Mēģini vēlreiz.");
      saveBlob(new Blob(parts, { type: "text/csv;charset=utf-8" }), filename);
      setState({ kind: "done", rows: known ? header : lines - 1 });
    } catch (error) {
      if (abort.signal.aborted) return;
      setState({
        kind: "error",
        message:
          error instanceof ExportFailure
            ? error.message
            : "Neizdevās sagatavot CSV. Mēģini vēlreiz.",
      });
    } finally {
      if (request.current === abort) request.current = null;
    }
  }

  return { state, block, start };
}

export function DiscoveryExportButton({
  exporter,
  total,
}: {
  exporter: ReturnType<typeof useDiscoveryExport>;
  total: number | null;
}) {
  const { state, block, start } = exporter;
  const running = state.kind === "running";
  const label = running
    ? "Sagatavo CSV"
    : block
      ? `Lejupielādēt CSV — nav pieejams. ${block}`
      : `Lejupielādēt CSV — visa atlase (${companies(total || 0)}), ne tikai redzamie`;
  return (
    <button
      type="button"
      className={styles.button}
      aria-disabled={Boolean(block) || running || undefined}
      aria-busy={running || undefined}
      aria-label={label}
      title={running ? undefined : block || label}
      onClick={start}
    >
      <Download size={15} aria-hidden="true" />
      <span className={styles.verb}>Lejupielādēt </span>CSV
    </button>
  );
}

export function DiscoveryExportMessage({
  exporter,
}: {
  exporter: ReturnType<typeof useDiscoveryExport>;
}) {
  const { state } = exporter;
  return (
    <p
      className={styles.message}
      data-tone={state.kind === "error" ? "error" : undefined}
      role="status"
    >
      {state.kind === "running" ? (
        <>
          Sagatavo CSV…{" "}
          {/* Visual progress only; the live region announces start and end. */}
          <span aria-hidden="true">
            {exportProgress(state.rows, state.total)}
          </span>
        </>
      ) : state.kind === "done" ? (
        `CSV lejupielādēts: ${companies(state.rows)}.`
      ) : state.kind === "error" || state.kind === "blocked" ? (
        state.message
      ) : null}
    </p>
  );
}
