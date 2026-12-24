import { useEffect, useState } from "react";
import type { FundingDetail } from "@shared/lib/funding";

export type RecordsTab = "payments" | "contracts";
type PageRequest = { projectId: string; tab: RecordsTab; offset: number };
const maximumOffset = 10_000;

/** What each tab holds: its empty text, its name and how to read it. */
export const recordKinds = {
  payments: {
    none: "maksājumu",
    label: "Projekta maksājumi",
    note: "Maksājumi reģistrēti projektam; tie nenorāda katra partnera vai izpildītāja saņemto summu.",
  },
  contracts: {
    none: "līgumu",
    label: "Projekta iepirkumu līgumi",
    note: "Līgumu summas norādītas bez PVN un nav faktiskie maksājumi.",
  },
};

const firstTab = (project: FundingDetail): RecordsTab =>
  project.payments.total ? "payments" : "contracts";

/**
 * A project's payments and contracts: the first pages come with the project,
 * later ones load per tab.
 */
export function useProjectRecords(project: FundingDetail) {
  const [tab, setTab] = useState(() => firstTab(project));
  const [data, setData] = useState(project);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [request, setRequest] = useState<PageRequest | null>(null);
  useEffect(() => {
    setData(project);
    setTab(firstTab(project));
    setRequest(null);
    setError("");
    setLoading(false);
  }, [project]);
  useEffect(() => {
    if (!request || request.projectId !== project.id) return;
    const abort = new AbortController();
    setLoading(true);
    setError("");
    fetch(`/api/v1/funding/${project.id}?offset=${request.offset}`, {
      signal: abort.signal,
    })
      .then(async (response) => {
        if (!response.ok) throw Error("Neizdevās ielādēt ierakstus.");
        return response.json();
      })
      .then((page: FundingDetail) => {
        if (abort.signal.aborted) return;
        if (!page[request.tab].items.length) {
          throw Error("Nākamie ieraksti šajā avota kopijā nav pieejami.");
        }
        setData((previous) => appendPage(previous, page, request.tab));
      })
      .catch((reason) => {
        if (!abort.signal.aborted) setError(reason.message);
      })
      .finally(() => {
        if (!abort.signal.aborted) setLoading(false);
      });
    return () => abort.abort();
  }, [project.id, request, attempt]);

  const shown = data[tab].items.length;
  const total = data[tab].total;
  const hasMore = shown < total && shown <= maximumOffset;

  function switchTab(next: RecordsTab) {
    if (next === tab) return;
    setTab(next);
    setRequest(null);
    setLoading(false);
    setError("");
  }
  function loadMore() {
    if (loading || !hasMore) return;
    setLoading(true);
    if (error && request?.tab === tab) {
      setAttempt((value) => value + 1);
      return;
    }
    setRequest({ projectId: project.id, tab, offset: shown });
  }

  return {
    tab,
    switchTab,
    payments: data.payments,
    contracts: data.contracts,
    loading,
    error,
    hasMore,
    /** More records exist beyond the API's offset limit. */
    capped: shown > maximumOffset && shown < total,
    loadMore,
  };
}
export type ProjectRecordsState = ReturnType<typeof useProjectRecords>;

/** The page's records join the open tab; the other tab stays as it was. */
function appendPage(
  previous: FundingDetail,
  page: FundingDetail,
  tab: RecordsTab,
): FundingDetail {
  if (tab === "payments")
    return {
      ...previous,
      payments: {
        ...page.payments,
        items: [...previous.payments.items, ...page.payments.items],
      },
    };
  return {
    ...previous,
    contracts: {
      ...page.contracts,
      items: [...previous.contracts.items, ...page.contracts.items],
    },
  };
}
