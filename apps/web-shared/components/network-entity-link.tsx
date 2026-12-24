/** A node's name, linked to its profile page when the source identifies one. */
import Link from "next/link";
import { ArrowUpRight } from "lucide-react";
import type { Network } from "@shared/lib/types";
import { entityHref } from "@shared/lib/network-graph";

export default function NetworkEntityLink({
  node,
}: {
  node: Network["nodes"][number];
}) {
  const href = entityHref(node);
  return href ? (
    <Link href={href}>
      {node.label}
      <ArrowUpRight size={12} />
    </Link>
  ) : (
    node.label
  );
}
