/**
 * Below the graph: the full list of connections (rendered only once opened)
 * and notes on what the graph's lines and limits mean.
 */
import { useState } from "react";
import { Info } from "lucide-react";
import NetworkEntityLink from "@shared/components/network-entity-link";
import type { Network } from "@shared/lib/types";
import { date, position } from "@shared/lib/format";
import type { Connection } from "@shared/lib/network-graph";
import { NETWORK_LIMITS } from "@shared/lib/network-labels";

export default function NetworkFooter({
  network,
  connections,
  grouped,
}: {
  network: Network;
  /** Edges grouped by endpoint pair. */
  connections: Map<string, Connection>;
  /** Whether the layout placed nodes in hop groups (large graphs). */
  grouped: boolean;
}) {
  const [listOpen, setListOpen] = useState(false);
  return (
    <div className="network-footer">
      <details
        className="network-list"
        onToggle={(e) => setListOpen(e.currentTarget.open)}
      >
        <summary>Saistību saraksts</summary>
        <ul className="network-connections">
          {listOpen &&
            [...connections.entries()].map(
              ([key, { source, target, edges }]) => (
                <li key={key}>
                  <strong>
                    <NetworkEntityLink node={source} />{" "}
                    <span aria-label="saistīts ar">→</span>{" "}
                    <NetworkEntityLink node={target} />
                  </strong>
                  <ul className="network-role-list">
                    {edges.map((edge) => (
                      <li key={edge.id}>
                        <span>{position(edge.label)}</span>
                        <small>
                          {edge.since ? `Kopš ${date(edge.since)}` : ""}
                        </small>
                      </li>
                    ))}
                  </ul>
                </li>
              ),
            )}
        </ul>
      </details>
      <details className="statement-info network-info">
        <summary>
          <Info size={13} /> Par saistībām
        </summary>
        <p>
          Bultas rāda reģistrētu dalību uzņēmumā, nevis obligāti kontroli.
          Personu līnijas rāda reģistrētas lomas; tās pašas par sevi nenozīmē
          īpašumtiesības.
        </p>
        {grouped && (
          <p>
            Lielā grafika mezgli izvietoti grupās pēc saistību soļiem.
            Novietojums nenorāda uzņēmumu hierarhiju. Attālinātā skatā nosaukumi
            paslēpti; pietuvini, lai tos lasītu.
          </p>
        )}
        <p>
          {network.max_depth} līmeņi. Līdz {NETWORK_LIMITS.nodes} mezgliem un{" "}
          {NETWORK_LIMITS.edges} saišu ierakstiem.
          {network.truncated
            ? " Sasniegts mezglu ierobežojums; izvēršanai atver saistītā uzņēmuma profilu."
            : ""}
        </p>
        {network.notes.map((note, i) => (
          <p key={i}>{note}</p>
        ))}
      </details>
    </div>
  );
}
