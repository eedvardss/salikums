"use client";
/**
 * A company's relationship graph: ownership and role links laid out as
 * cards, with depth and zoom controls. This file composes the pieces; the
 * loading, camera, lookups and each visual part live in their own modules.
 */
import { useEffect, useId, useRef, useState } from "react";
import { LoaderCircle } from "lucide-react";
import styles from "./network.module.css";
import { TabTitle } from "@design/company-tab-ui";
import NetworkCanvas from "./network-canvas";
import NetworkCard from "./network-card";
import NetworkCardDetails from "./network-card-details";
import NetworkEdges from "./network-edges";
import NetworkFooter from "./network-footer";
import NetworkOverview from "./network-overview";
import NetworkToolbar from "./network-toolbar";
import { useNetworkCamera } from "@shared/components/use-network-camera";
import { useNetworkLookups } from "@shared/components/use-network-lookups";
import { useNetworkView } from "@shared/components/use-network-view";
import { useScrollViewport } from "@shared/components/use-scroll-viewport";
import {
  CARD_HEIGHT,
  CARD_WIDTH,
  EXPANDED_CARD_MAX_HEIGHT,
  expandedCardHeight,
} from "@shared/lib/network-layout";
import {
  CARD_ZOOM,
  isOnScreen,
  SELECTED_MIN_ZOOM,
  type Box,
} from "@shared/lib/network-camera";
import { pathsTouching } from "@shared/lib/network-graph";
import { NETWORK_LIMITS } from "@shared/lib/network-labels";

export default function RelationshipGraph({ id }: { id: string }) {
  const [showPeople, setShowPeople] = useState(true);
  const [depth, setDepth] = useState(2);
  return (
    <>
      <TabTitle
        actions={
          <label className={styles.option}>
            <input
              type="checkbox"
              checked={showPeople}
              onChange={(e) => setShowPeople(e.target.checked)}
            />
            Rādīt personas
          </label>
        }
      >
        Saistības
      </TabTitle>
      <GraphView
        key={`${id}:${showPeople}`}
        id={id}
        showPeople={showPeople}
        depth={depth}
        setDepth={setDepth}
      />
    </>
  );
}

function GraphView({
  id,
  showPeople,
  depth,
  setDepth,
}: {
  id: string;
  showPeople: boolean;
  depth: number;
  setDepth: (depth: number) => void;
}) {
  const root = `company:${id}`;
  const marker = useId().replace(/:/g, "");
  const canvasRef = useRef<HTMLDivElement>(null);
  const [zoom, setZoom] = useState(1);
  const graph = useNetworkView({
    id,
    root,
    showPeople,
    depth,
    canvasRef,
    setZoom,
  });
  const { data, layout, selected, error, loading } = graph;
  const lookups = useNetworkLookups(data, layout, selected);
  const camera = useNetworkCamera({ canvasRef, layout, root, zoom, setZoom });
  const [shownPeople, setShownPeople] = useState(6);
  useEffect(() => setShownPeople(6), [selected]);
  const viewport = useScrollViewport(canvasRef, layout, zoom);

  if (error && !data)
    return (
      <div className="empty-inline">
        {error}{" "}
        <button className="text-button" onClick={graph.retry}>
          Mēģināt vēlreiz
        </button>
      </div>
    );
  if (!data || !layout)
    return (
      <p className="loading-inline">
        <LoaderCircle size={16} className="spin" />
        Ielādē saistības…
      </p>
    );
  if (!data.edges.length)
    return (
      <p className="empty-inline">Šajā datu kopijā nav publicētu saistību.</p>
    );

  const network = data;
  const onScreen = (box: Box) => isOnScreen(box, zoom, viewport);
  const cardHeight = (node: string) =>
    selected === node ? expandedCardHeight(network, node) : CARD_HEIGHT;
  // Opening a card lays the graph out again around it, keeping it in place.
  // A failed layout is retried with the same choice.
  const choose = async (company: string) => {
    const next = selected === company ? null : company;
    const nextLayout = await graph.layoutWith(
      network,
      next,
      () => void choose(company),
    );
    if (!nextLayout) return;
    // The zoom may have changed while the layout ran.
    camera.holdInPlace(
      company,
      layout,
      next ? expandedCardHeight(network, company) : CARD_HEIGHT,
    );
    if (next && camera.currentZoom() < SELECTED_MIN_ZOOM)
      setZoom(SELECTED_MIN_ZOOM);
    graph.showSelection(next, { data: network, layout: nextLayout });
  };
  const select = (company: string) => void choose(company);

  return (
    <>
      <NetworkToolbar
        network={network}
        setDepth={setDepth}
        loading={loading}
        counts={lookups.counts}
        zoom={zoom}
        onZoomOut={camera.zoomOut}
        onZoomReset={() => camera.scaleTo(1)}
        onZoomIn={camera.zoomIn}
        onFit={camera.fit}
        onCentreRoot={() => camera.centreRoot(cardHeight(root))}
      />
      {network.truncated && (
        <p className={styles.notice}>
          Šajā līmenī parādīti līdz {NETWORK_LIMITS.nodes} uzņēmumu un personu
          ierakstiem un {NETWORK_LIMITS.edges} savienojumiem. Atveriet saistīto
          uzņēmumu, lai turpinātu no tā.
        </p>
      )}
      {error && (
        <p className={styles.notice} role="alert">
          {error}{" "}
          <button className="text-button" onClick={graph.retry}>
            Mēģināt vēlreiz
          </button>
        </p>
      )}
      <NetworkCanvas
        canvasRef={canvasRef}
        loading={loading}
        width={layout.width}
        height={layout.height}
        zoom={zoom}
        onZoomIn={camera.zoomIn}
        onZoomOut={camera.zoomOut}
      >
        <NetworkEdges
          layout={layout}
          bounds={lookups.bounds}
          nodes={lookups.nodes}
          selected={selected}
          markerId={marker}
          onScreen={onScreen}
        />
        {layout.sections.map((section) => (
          <div
            key={section.label}
            className={styles.sectionLabel}
            style={{ top: section.y }}
          >
            {section.label}
          </div>
        ))}
        {zoom < CARD_ZOOM && (
          <NetworkOverview layout={layout} root={root} onScreen={onScreen} />
        )}
        {zoom >= CARD_ZOOM &&
          layout.companies
            .filter((node) => {
              const p = layout.coords.get(node.id)!;
              return onScreen({
                x: p.x,
                y: p.y,
                width: CARD_WIDTH,
                height:
                  selected === node.id ? EXPANDED_CARD_MAX_HEIGHT : CARD_HEIGHT,
              });
            })
            .map((node) => (
              <NetworkCard
                key={node.id}
                node={node}
                position={layout.coords.get(node.id)!}
                height={cardHeight(node.id)}
                isRoot={node.id === root}
                expanded={selected === node.id}
                people={lookups.personCounts.get(node.id)?.size || 0}
                onSelect={select}
              >
                {selected === node.id && (
                  <NetworkCardDetails
                    node={node}
                    nodes={lookups.nodes}
                    people={lookups.people}
                    shownPeople={shownPeople}
                    onShowMorePeople={() => setShownPeople((n) => n + 10)}
                    relations={pathsTouching(layout.paths, selected)}
                    shared={lookups.shared}
                    onSelect={select}
                  />
                )}
              </NetworkCard>
            ))}
      </NetworkCanvas>
      <NetworkFooter
        network={network}
        connections={lookups.connections}
        grouped={layout.companies.length > 500}
      />
    </>
  );
}
