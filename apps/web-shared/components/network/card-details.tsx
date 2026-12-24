/**
 * What an expanded graph card shows: profile links, the people linked to it,
 * its ownership relations, and companies it shares people with.
 */
import Link from "next/link";
import { ArrowRight, ArrowUpRight } from "lucide-react";
import ScrollResults from "../scroll-results";
import { classes, Counted } from "@design/network";
import NetworkEntityLink from "../network-entity-link";
import type { Network } from "../../lib/types";
import { companyLabel, type OwnershipLayout } from "../../lib/network-layout";
import { nodeTitle, uniqueRoleList } from "../../lib/network-labels";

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
    <div className={classes.details}>
      {node.person_ref && (
        <Link
          className={classes.open}
          href={`/person/${encodeURIComponent(node.person_ref)}`}
        >
          Atvērt personu <ArrowUpRight size={13} />
        </Link>
      )}
      {node.registration_number && (
        <Link
          className={classes.open}
          href={`/company/${node.registration_number}`}
        >
          Atvērt uzņēmumu <ArrowUpRight size={13} />
        </Link>
      )}
      {people.length > 0 && (
        <div className={classes.people}>
          <h4 className={classes.peopleHeading}>
            <Counted label="Personas" count={people.length} />
          </h4>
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
        <div className={classes.relations}>
          {relations.map((path) => {
            const peer = nodes.get(
              path.target === node.id ? path.source : path.target,
            );
            if (!peer) return null;
            return (
              <button
                key={path.key}
                type="button"
                className={classes.peer}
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
        <details className={classes.shared}>
          <summary>
            <Counted
              label="Kopīgas personas ar citiem uzņēmumiem"
              count={shared.size}
            />
          </summary>
          <ul>
            {[...shared.entries()].map(([company, persons]) => {
              const peer = nodes.get(company);
              if (!peer) return null;
              return (
                <li key={company}>
                  <button
                    type="button"
                    className={classes.sharedCompany}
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
        <p className={classes.notice}>
          Saistību informācija pieejama pilnajā sarakstā.
        </p>
      )}
    </div>
  );
}
