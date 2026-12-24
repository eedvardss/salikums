/**
 * What an expanded graph card shows: profile links, the people linked to it,
 * its ownership relations, and companies it shares people with.
 */
import Link from "next/link";
import { ArrowRight, ArrowUpRight } from "lucide-react";
import ScrollResults from "./scroll-results";
import NetworkEntityLink from "@shared/components/network-entity-link";
import type { Network } from "@shared/lib/types";
import { companyLabel, type OwnershipLayout } from "@shared/lib/network-layout";
import { nodeTitle, uniqueRoleList } from "@shared/lib/network-labels";

type Node = Network["nodes"][number];

export default function NetworkCardDetails({
  node,
  nodes,
  people,
  shownPeople,
  onShowMorePeople,
  relations,
  shared,
  onSelect,
}: {
  node: Node;
  nodes: Map<string, Node>;
  people: { node: Node; edges: Network["edges"] }[];
  shownPeople: number;
  onShowMorePeople: () => void;
  /** Laid-out paths that start or end at this card. */
  relations: OwnershipLayout["paths"];
  /** Other companies sharing people with this card, mapped to those people. */
  shared: Map<string, Set<string>>;
  onSelect: (id: string) => void;
}) {
  return (
    <div className="ownership-inline">
      {node.person_ref && (
        <Link
          className="ownership-open"
          href={`/person/${encodeURIComponent(node.person_ref)}`}
        >
          Atvērt personu <ArrowUpRight size={13} />
        </Link>
      )}
      {node.registration_number && (
        <Link
          className="ownership-open"
          href={`/company/${node.registration_number}`}
        >
          Atvērt uzņēmumu <ArrowUpRight size={13} />
        </Link>
      )}
      {people.length > 0 && (
        <div className="ownership-people">
          <div className="ownership-subheading">
            Personas <span>{people.length}</span>
          </div>
          <ScrollResults
            label="Saistītās personas"
            hasMore={shownPeople < people.length}
            onLoadMore={onShowMorePeople}
            resetKey={node.id}
          >
            <ul>
              {people.slice(0, shownPeople).map(({ node, edges }) => (
                <li key={node.id}>
                  <div>
                    <NetworkEntityLink node={node} />
                    <small>{uniqueRoleList(edges)}</small>
                  </div>
                </li>
              ))}
            </ul>
          </ScrollResults>
        </div>
      )}
      {relations.length > 0 && (
        <div className="ownership-relations">
          {relations.map((path) => {
            const peer = nodes.get(
              path.target === node.id ? path.source : path.target,
            );
            if (!peer) return null;
            return (
              <button
                key={path.key}
                type="button"
                onClick={() => onSelect(peer.id)}
              >
                <span>{uniqueRoleList(path.records)}</span>
                <strong>{nodeTitle(peer)}</strong>
                <ArrowRight size={13} />
              </button>
            );
          })}
        </div>
      )}
      {shared.size > 0 && (
        <details className="ownership-shared">
          <summary>
            Kopīgas personas ar citiem uzņēmumiem <span>{shared.size}</span>
          </summary>
          <ul>
            {[...shared.entries()].map(([company, persons]) => {
              const peer = nodes.get(company);
              if (!peer) return null;
              return (
                <li key={company}>
                  <button
                    className="text-button"
                    onClick={() => onSelect(company)}
                  >
                    {companyLabel(peer)}
                    <ArrowRight size={13} />
                  </button>
                  <small>
                    {[...persons]
                      .flatMap((person) => nodes.get(person)?.label ?? [])
                      .join(" · ")}
                  </small>
                </li>
              );
            })}
          </ul>
        </details>
      )}
      {!people.length && !relations.length && (
        <p className="network-limit">
          Saistību informācija pieejama pilnajā sarakstā.
        </p>
      )}
    </div>
  );
}
