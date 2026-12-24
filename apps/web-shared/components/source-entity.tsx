import {
  sourceEntityName,
  unlinkedExplanation,
  type FundingSourceEntity,
} from "@shared/lib/funding";
import styles from "@design/source-entity.module.css";

/**
 * An organisation exactly as the publisher names and identifies it. It has no
 * company profile link or badge: our company-register copy has no such entry.
 */
export default function SourceEntity({
  entity,
}: {
  entity: FundingSourceEntity;
}) {
  return (
    <span className={styles.entity}>
      <span className={styles.name}>{sourceEntityName(entity)}</span>{" "}
      <span className={styles.meta} title={unlinkedExplanation}>
        Reģ. nr. {entity.identifier} · nav saistīts ar UR
      </span>
    </span>
  );
}
