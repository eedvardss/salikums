"use client";
import {
  useEffect,
  useId,
  useLayoutEffect,
  useCallback,
  useMemo,
  useRef,
  useState,
} from "react";
import Link from "next/link";
import ScrollResults from "./scroll-results";
import {
  LoaderCircle,
  ArrowUpRight,
  Info,
  Building2,
  UserRound,
  ChevronDown,
  ArrowRight,
  Plus,
  Minus,
  Maximize2,
  LocateFixed,
} from "lucide-react";
import type { Network } from "@/lib/types";
import {
  ownershipLayout,
  companyPeople,
  companyLabel,
  CARD_HEIGHT,
  CARD_WIDTH,
  expandedCardHeight,
  type OwnershipLayout,
} from "../lib/network-layout";
import { position, date, plural } from "@/lib/format";

// Reuse source data when switching presentation or collapsing a loaded level.
const sourceCache = new Map<
  string,
  { at: number; request: Promise<Network> }
>();
function fetchNetwork(url: string) {
  const cached = sourceCache.get(url);
  if (cached && Date.now() - cached.at < 300000) return cached.request;
  const request = fetch(url)
    .then((r) => {
      if (!r.ok) throw new Error("Neizdevās ielādēt grafiku.");
      return r.json() as Promise<Network>;
    })
    .catch((error) => {
      sourceCache.delete(url);
      throw error;
    });
  if (sourceCache.size >= 24)
    sourceCache.delete(sourceCache.keys().next().value!);
  sourceCache.set(url, { at: Date.now(), request });
  return request;
}

const counted = (value: number, one: string, other: string) =>
  `${value} ${plural(value, one, other)}`;

export default function RelationshipGraph({ id }: { id: string }) {
  const [showPeople, setShowPeople] = useState(true);
  const [depth, setDepth] = useState(2);
  return (
    <>
      <div className="preview-network-options">
        <label>
          <input
            type="checkbox"
            checked={showPeople}
            onChange={(e) => setShowPeople(e.target.checked)}
          />{" "}
          Personas
        </label>
      </div>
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
  const cache = useRef(
    new Map<number, Promise<{ data: Network; layout: OwnershipLayout }>>(),
  );
  const [view, setView] = useState<{
    data: Network;
    layout: OwnershipLayout;
  } | null>(null);
  const data = view?.data || null;
  const layout = view?.layout || null;
  const [viewport, setViewport] = useState({
    left: 0,
    top: 0,
    width: 1200,
    height: 600,
  });
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [attempt, setAttempt] = useState(0);
  const [selected, setSelected] = useState<string | null>(null);
  const [shownPeople, setShownPeople] = useState(6);
  const [listOpen, setListOpen] = useState(false);
  const [zoom, setZoom] = useState(1);
  const camera = useRef<{ id: string; x: number; y: number } | null>(null);
  const drag = useRef<{
    x: number;
    y: number;
    left: number;
    top: number;
  } | null>(null);
  const selectionRequest = useRef(0);
  const load = useCallback(
    (level: number) => {
      let pending = cache.current.get(level);
      if (!pending) {
        pending = fetchNetwork(
          `/api/v1/companies/${id}/relationships?depth=${level}`,
        )
          .then(async (data) => ({
            data,
            layout: await ownershipLayout(
              data,
              root,
              canvasRef.current?.clientWidth || window.innerWidth,
              null,
              showPeople,
            ),
          }))
          .catch((error) => {
            cache.current.delete(level);
            throw error;
          });
        cache.current.set(level, pending);
      }
      return pending;
    },
    [id, root, showPeople],
  );
  useEffect(() => {
    let current = true;
    selectionRequest.current++;
    setLoading(true);
    setError("");
    load(depth)
      .then((result) => {
        if (!current) return;
        setView(result);
        setSelected(null);
        setZoom(1);
      })
      .catch(() => {
        if (current) setError("Neizdevās ielādēt saistības.");
      })
      .finally(() => {
        if (current) setLoading(false);
      });
    return () => {
      current = false;
    };
  }, [depth, attempt, load]);
  useEffect(() => {
    if (!data?.can_expand || loading) return;
    const timer = setTimeout(() => {
      void load(data.depth + 1).catch(() => {});
    }, 300);
    return () => clearTimeout(timer);
  }, [data, loading, load]);
  const people = useMemo(
    () => (data && selected ? companyPeople(data, selected) : []),
    [data, selected],
  );
  useLayoutEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || !layout) return;
    const anchor = camera.current;
    const point = layout.coords.get(anchor?.id || root);
    if (!point) return;
    canvas.scrollLeft = Math.max(
      0,
      point.x * zoom -
        (anchor?.x ?? (canvas.clientWidth - CARD_WIDTH * zoom) / 2),
    );
    canvas.scrollTop = Math.max(
      0,
      point.y * zoom -
        (anchor?.y ?? (canvas.clientHeight - CARD_HEIGHT * zoom) / 2),
    );
    camera.current = null;
  }, [layout, root]);
  useEffect(() => setShownPeople(6), [selected]);
  useLayoutEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const update = () =>
      setViewport({
        left: canvas.scrollLeft,
        top: canvas.scrollTop,
        width: canvas.clientWidth,
        height: canvas.clientHeight,
      });
    update();
    const observer = new ResizeObserver(update);
    observer.observe(canvas);
    canvas.addEventListener("scroll", update, { passive: true });
    return () => {
      observer.disconnect();
      canvas.removeEventListener("scroll", update);
    };
  }, [layout, zoom]);
  const personCounts = useMemo(() => {
    const counts = new Map<string, Set<string>>();
    const persons = new Set(
      data?.nodes.filter((n) => n.type === "person").map((n) => n.id),
    );
    for (const edge of data?.edges || []) {
      const person = persons.has(edge.source)
        ? edge.source
        : persons.has(edge.target)
          ? edge.target
          : null;
      if (!person) continue;
      const company = person === edge.source ? edge.target : edge.source;
      if (!counts.has(company)) counts.set(company, new Set());
      counts.get(company)!.add(person);
    }
    return counts;
  }, [data]);
  // Derived once per source/layout: scrolling re-renders on every frame.
  const nodes = useMemo(
    () => new Map(data?.nodes.map((n) => [n.id, n])),
    [data],
  );
  const connections = useMemo(() => {
    const byPair = new Map<string, Network["edges"]>();
    for (const edge of data?.edges || []) {
      const key = [edge.source, edge.target].sort().join("|");
      const edges = byPair.get(key);
      if (edges) edges.push(edge);
      else byPair.set(key, [edge]);
    }
    return byPair;
  }, [data]);
  const nodeCounts = useMemo(
    () => ({
      companies: data?.nodes.filter((n) => n.type === "company").length || 0,
      people: data?.nodes.filter((n) => n.type === "person").length || 0,
    }),
    [data],
  );
  const pathBounds = useMemo(
    () =>
      new Map(
        layout?.paths.map((path) => {
          const xs = path.points.map((p) => p.x),
            ys = path.points.map((p) => p.y);
          const x = Math.min(...xs),
            y = Math.min(...ys);
          return [
            path.key,
            { x, y, width: Math.max(...xs) - x, height: Math.max(...ys) - y },
          ];
        }),
      ),
    [layout],
  );
  // These are corroborated shared source identities, never inferred from names.
  const shared = useMemo(() => {
    const companies = new Map<string, Set<string>>();
    const selectedPeople = new Set(people.map((p) => p.node.id));
    for (const edge of data?.edges || []) {
      const person = selectedPeople.has(edge.source)
        ? edge.source
        : selectedPeople.has(edge.target)
          ? edge.target
          : null;
      const company = person === edge.source ? edge.target : edge.source;
      if (
        !person ||
        company === selected ||
        nodes.get(company)?.type !== "company"
      )
        continue;
      if (!companies.has(company)) companies.set(company, new Set());
      companies.get(company)!.add(person);
    }
    return companies;
  }, [data, people, selected, nodes]);
  const setScale = (scale: number) => {
    const canvas = canvasRef.current;
    const next = Math.max(0.0002, Math.min(1.6, scale));
    if (!canvas) return;
    const x = (canvas.scrollLeft + canvas.clientWidth / 2) / zoom;
    const y = (canvas.scrollTop + canvas.clientHeight / 2) / zoom;
    setZoom(next);
    requestAnimationFrame(() =>
      canvas.scrollTo({
        left: x * next - canvas.clientWidth / 2,
        top: y * next - canvas.clientHeight / 2,
      }),
    );
  };
  const fit = () => {
    const canvas = canvasRef.current;
    if (!canvas || !layout) return;
    setZoom(
      Math.max(
        0.0002,
        Math.min(
          1,
          (canvas.clientWidth - 16) / layout.width,
          (canvas.clientHeight - 16) / layout.height,
        ),
      ),
    );
    requestAnimationFrame(() => canvas.scrollTo({ left: 0, top: 0 }));
  };
  const centerRoot = () => {
    const canvas = canvasRef.current,
      point = layout?.coords.get(root);
    if (!canvas || !point) return;
    setZoom(1);
    requestAnimationFrame(() =>
      canvas.scrollTo({
        left: point.x + CARD_WIDTH / 2 - canvas.clientWidth / 2,
        top:
          point.y +
          (selected === root && data
            ? expandedCardHeight(data, root)
            : CARD_HEIGHT) /
            2 -
          canvas.clientHeight / 2,
      }),
    );
  };
  if (error && !data)
    return (
      <div className="empty-inline">
        {error}{" "}
        <button className="text-button" onClick={() => setAttempt(attempt + 1)}>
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

  const visible = (x: number, y: number, width: number, height: number) =>
    (x + width) * zoom >= viewport.left - 100 &&
    x * zoom <= viewport.left + viewport.width + 100 &&
    (y + height) * zoom >= viewport.top - 100 &&
    y * zoom <= viewport.top + viewport.height + 100;
  const network = data;
  const entityLink = (node: Network["nodes"][number]) => {
    const href = node.registration_number
      ? `/company/${node.registration_number}`
      : node.person_ref
        ? `/person/${encodeURIComponent(node.person_ref)}`
        : null;
    return href ? (
      <Link href={href}>
        {node.label}
        <ArrowUpRight size={12} />
      </Link>
    ) : (
      node.label
    );
  };
  const ownership = layout.paths.filter(
    (p) => p.source === selected || p.target === selected,
  );
  const choose = async (company: string) => {
    const request = ++selectionRequest.current;
    const next = selected === company ? null : company;
    const nextLayout = await ownershipLayout(
      network,
      root,
      canvasRef.current?.clientWidth,
      next,
      showPeople,
    ).catch(() => {
      setError("Neizdevās izkārtot saistības. Mēģini vēlreiz.");
      return null;
    });
    if (!nextLayout || request !== selectionRequest.current) return;
    const canvas = canvasRef.current,
      point = layout.coords.get(company);
    if (canvas && point)
      camera.current = {
        id: company,
        x: Math.max(
          16,
          Math.min(
            point.x * zoom - canvas.scrollLeft,
            canvas.clientWidth - CARD_WIDTH * Math.max(0.85, zoom) - 16,
          ),
        ),
        y: Math.max(
          16,
          Math.min(
            point.y * zoom - canvas.scrollTop,
            120,
            canvas.clientHeight -
              (next ? expandedCardHeight(network, company) : CARD_HEIGHT) *
                Math.max(0.85, zoom) -
              16,
          ),
        ),
      };
    if (next && zoom < 0.85) setZoom(0.85);
    setSelected(next);
    setView({ data: network, layout: nextLayout });
  };

  return (
    <>
      <div className="network-toolbar">
        <div
          className="network-depth"
          role="group"
          aria-label="Saistību dziļums"
        >
          <button
            type="button"
            disabled={depth <= 1}
            aria-label="Samazināt saistību dziļumu"
            title="Paslēpt ārējo saistību līmeni"
            onClick={() => setDepth(depth - 1)}
          >
            −1
          </button>
          <span aria-live="polite">{network.depth}. līmenis</span>
          <button
            type="button"
            disabled={loading || !network.can_expand}
            aria-label="Palielināt saistību dziļumu"
            title={
              network.can_expand
                ? "Pievienot nākamo saistību līmeni"
                : network.truncated
                  ? "Sasniegts grafika apjoma ierobežojums"
                  : "Šajā līmenī nav pieejama tālāka izvēršana"
            }
            onClick={() => setDepth(network.depth + 1)}
          >
            +1
          </button>
        </div>
        <span className="network-count" role="status">
          {loading ? (
            <>
              <LoaderCircle size={13} className="spin" /> Ielādē…
            </>
          ) : (
            `${counted(nodeCounts.companies, "uzņēmums", "uzņēmumi")} · ${counted(nodeCounts.people, "persona", "personas")}`
          )}
        </span>
        <div
          className="network-camera"
          role="group"
          aria-label="Grafika mērogs"
        >
          <button
            type="button"
            aria-label="Attālināt"
            title="Attālināt"
            disabled={zoom <= 0.0002}
            onClick={() => setScale(zoom / 1.25)}
          >
            <Minus size={15} />
          </button>
          <button
            type="button"
            className="network-scale"
            aria-label="Atjaunot 100% mērogu"
            onClick={() => setScale(1)}
          >
            {zoom < 0.1
              ? (zoom * 100).toFixed(zoom < 0.01 ? 2 : 1)
              : Math.round(zoom * 100)}
            %
          </button>
          <button
            type="button"
            aria-label="Tuvināt"
            title="Tuvināt"
            disabled={zoom >= 1.6}
            onClick={() => setScale(zoom * 1.25)}
          >
            <Plus size={15} />
          </button>
          <button
            type="button"
            aria-label="Ietilpināt visu grafiku"
            title="Ietilpināt visu grafiku"
            onClick={fit}
          >
            <Maximize2 size={15} />
          </button>
          <button
            type="button"
            aria-label="Centrēt sākuma uzņēmumu"
            title="Centrēt sākuma uzņēmumu"
            onClick={centerRoot}
          >
            <LocateFixed size={15} />
          </button>
        </div>
      </div>
      {network.truncated && (
        <p className="network-limit">
          Šajā līmenī parādīti līdz 120 uzņēmumu un personu ierakstiem un 400
          savienojumiem. Atveriet saistīto uzņēmumu, lai turpinātu no tā.
        </p>
      )}
      {error && (
        <p className="network-error" role="alert">
          {error}{" "}
          <button
            className="text-button"
            onClick={() => setAttempt(attempt + 1)}
          >
            Mēģināt vēlreiz
          </button>
        </p>
      )}
      <div
        ref={canvasRef}
        className="network-container ownership-canvas"
        aria-busy={loading}
        tabIndex={0}
        aria-label="Ritināma uzņēmumu dalības shēma"
        onMouseDown={(e) => {
          if (
            e.button !== 0 ||
            (e.target as HTMLElement).closest(
              "button,a,summary,.ownership-inline",
            )
          )
            return;
          const canvas = e.currentTarget;
          drag.current = {
            x: e.clientX,
            y: e.clientY,
            left: canvas.scrollLeft,
            top: canvas.scrollTop,
          };
          e.preventDefault();
          canvas.dataset.dragging = "true";
        }}
        onMouseMove={(e) => {
          if (drag.current) {
            e.currentTarget.scrollLeft =
              drag.current.left - (e.clientX - drag.current.x);
            e.currentTarget.scrollTop =
              drag.current.top - (e.clientY - drag.current.y);
          }
        }}
        onMouseUp={(e) => {
          drag.current = null;
          delete e.currentTarget.dataset.dragging;
        }}
        onMouseLeave={(e) => {
          drag.current = null;
          delete e.currentTarget.dataset.dragging;
        }}
        onKeyDown={(e) => {
          if (e.target !== e.currentTarget) return;
          if (e.key === "+" || e.key === "=") {
            e.preventDefault();
            setScale(zoom * 1.25);
          }
          if (e.key === "-") {
            e.preventDefault();
            setScale(zoom / 1.25);
          }
        }}
      >
        <div
          className="ownership-extent"
          style={{ width: layout.width * zoom, height: layout.height * zoom }}
        >
          <div
            className="ownership-stage"
            style={{
              width: layout.width,
              height: layout.height,
              transform: `scale(${zoom})`,
            }}
          >
            <svg
              width={layout.width}
              height={layout.height}
              aria-hidden="true"
              className="ownership-lines"
            >
              <defs>
                <marker
                  id={marker}
                  markerWidth="7"
                  markerHeight="7"
                  refX="6"
                  refY="3.5"
                  orient="auto"
                >
                  <path
                    d="M0 0 L6 3.5 L0 7"
                    fill="none"
                    stroke="context-stroke"
                    strokeWidth="1.1"
                  />
                </marker>
              </defs>
              {layout.paths
                .filter((path) => {
                  const bounds = pathBounds.get(path.key)!;
                  return visible(
                    bounds.x,
                    bounds.y,
                    bounds.width,
                    bounds.height,
                  );
                })
                .map((path) => (
                  <path
                    key={path.key}
                    d={path.d}
                    fill="none"
                    stroke={
                      path.source === selected || path.target === selected
                        ? "#528273"
                        : nodes.get(path.source)?.type === "person"
                          ? "#b8b4ad"
                          : "#d9e2dc"
                    }
                    opacity={
                      selected &&
                      path.source !== selected &&
                      path.target !== selected
                        ? 0.25
                        : 1
                    }
                    strokeWidth={
                      path.source === selected || path.target === selected
                        ? 1.8
                        : 1.3
                    }
                    strokeLinejoin="round"
                    markerEnd={
                      path.records.some(
                        (e) =>
                          nodes.get(e.source)?.type === "person" ||
                          nodes.get(e.target)?.type === "person",
                      )
                        ? undefined
                        : `url(#${marker})`
                    }
                  >
                    <title>
                      {path.records.map((e) => position(e.label)).join(" · ")}
                    </title>
                  </path>
                ))}
            </svg>
            {layout.sections.map((section) => (
              <div
                key={section.label}
                className="ownership-section-label"
                style={{ top: section.y }}
              >
                {section.label}
              </div>
            ))}
            {zoom < 0.3 && (
              <svg
                className="ownership-lines"
                width={layout.width}
                height={layout.height}
                aria-hidden="true"
              >
                {layout.companies
                  .filter((node) => {
                    const p = layout.coords.get(node.id)!;
                    return visible(p.x, p.y, CARD_WIDTH, CARD_HEIGHT);
                  })
                  .map((node) => {
                    const p = layout.coords.get(node.id)!;
                    return (
                      <rect
                        key={node.id}
                        x={p.x}
                        y={p.y}
                        width={CARD_WIDTH}
                        height={CARD_HEIGHT}
                        rx={8}
                        fill={
                          node.id === root
                            ? "#1c6c57"
                            : node.type === "person"
                              ? "#ece9e3"
                              : "#e2ece7"
                        }
                        stroke="#97a89d"
                      />
                    );
                  })}
              </svg>
            )}
            {zoom >= 0.3 &&
              layout.companies
                .filter((node) => {
                  const p = layout.coords.get(node.id)!;
                  return visible(
                    p.x,
                    p.y,
                    CARD_WIDTH,
                    selected === node.id ? 340 : CARD_HEIGHT,
                  );
                })
                .map((node) => {
                  const p = layout.coords.get(node.id)!,
                    count = personCounts.get(node.id)?.size || 0;
                  return (
                    <div
                      key={node.id}
                      className={`ownership-card${node.type === "person" ? " ownership-person" : ""}${node.id === root ? " ownership-root" : ""}${selected === node.id ? " is-expanded" : ""}`}
                      style={{
                        left: p.x,
                        top: p.y,
                        width: CARD_WIDTH,
                        height:
                          selected === node.id
                            ? expandedCardHeight(network, node.id)
                            : CARD_HEIGHT,
                      }}
                    >
                      <button
                        type="button"
                        className="ownership-node"
                        aria-label={`${node.label}: parādīt saistības`}
                        aria-expanded={selected === node.id}
                        onClick={() => void choose(node.id)}
                        title={node.label}
                      >
                        {node.type === "person" ? (
                          <UserRound size={17} strokeWidth={1.6} />
                        ) : (
                          <Building2 size={17} strokeWidth={1.6} />
                        )}
                        <span className="ownership-node-label">
                          {node.type === "person"
                            ? node.label
                            : companyLabel(node)}
                        </span>
                        <span className="ownership-node-meta">
                          {count > 0 ? (
                            <>
                              <UserRound size={12} />
                              {counted(count, "persona", "personas")}
                            </>
                          ) : node.type === "person" ? (
                            "Persona"
                          ) : (
                            node.registration_number || ""
                          )}
                          <ChevronDown size={12} />
                        </span>
                      </button>
                      {selected === node.id && (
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
                                onLoadMore={() =>
                                  setShownPeople((value) => value + 10)
                                }
                                resetKey={selected || ""}
                              >
                                <ul>
                                  {people
                                    .slice(0, shownPeople)
                                    .map(({ node, edges }) => (
                                      <li key={node.id}>
                                        <div>
                                          {entityLink(node)}
                                          <small>
                                            {[
                                              ...new Set(
                                                edges.map((e) =>
                                                  position(e.label),
                                                ),
                                              ),
                                            ].join(" · ")}
                                          </small>
                                        </div>
                                      </li>
                                    ))}
                                </ul>
                              </ScrollResults>
                            </div>
                          )}
                          {ownership.length > 0 && (
                            <div className="ownership-relations">
                              {ownership.map((path) => {
                                const incoming = path.target === selected;
                                const peer = nodes.get(
                                  incoming ? path.source : path.target,
                                )!;
                                return (
                                  <button
                                    key={path.key}
                                    type="button"
                                    onClick={() => void choose(peer.id)}
                                  >
                                    <span>
                                      {path.records
                                        .map((e) => position(e.label))
                                        .filter((v, i, a) => a.indexOf(v) === i)
                                        .join(" · ")}
                                    </span>
                                    <strong>
                                      {peer.type === "person"
                                        ? peer.label
                                        : companyLabel(peer)}
                                    </strong>
                                    <ArrowRight size={13} />
                                  </button>
                                );
                              })}
                            </div>
                          )}
                          {shared.size > 0 && (
                            <details className="ownership-shared">
                              <summary>
                                Kopīgas personas ar citiem uzņēmumiem{" "}
                                <span>{shared.size}</span>
                              </summary>
                              <ul>
                                {[...shared.entries()].map(
                                  ([company, persons]) => (
                                    <li key={company}>
                                      <button
                                        className="text-button"
                                        onClick={() => void choose(company)}
                                      >
                                        {companyLabel(nodes.get(company)!)}
                                        <ArrowRight size={13} />
                                      </button>
                                      <small>
                                        {[...persons]
                                          .map(
                                            (person) =>
                                              nodes.get(person)!.label,
                                          )
                                          .join(" · ")}
                                      </small>
                                    </li>
                                  ),
                                )}
                              </ul>
                            </details>
                          )}
                          {!people.length && !ownership.length && (
                            <p className="network-limit">
                              Saistību informācija pieejama pilnajā sarakstā.
                            </p>
                          )}
                        </div>
                      )}
                    </div>
                  );
                })}
          </div>
        </div>
      </div>
      <div className="network-footer">
        <details
          className="network-list"
          onToggle={(e) => setListOpen(e.currentTarget.open)}
        >
          <summary>Saistību saraksts</summary>
          <ul className="network-connections">
            {listOpen &&
              [...connections.entries()].map(([key, edges]) => (
                <li key={key}>
                  <strong>
                    {entityLink(nodes.get(edges[0].source)!)}{" "}
                    <span aria-label="saistīts ar">→</span>{" "}
                    {entityLink(nodes.get(edges[0].target)!)}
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
              ))}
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
          {layout.companies.length > 500 && (
            <p>
              Lielā grafika mezgli izvietoti grupās pēc saistību soļiem.
              Novietojums nenorāda uzņēmumu hierarhiju. Attālinātā skatā
              nosaukumi paslēpti; pietuvini, lai tos lasītu.
            </p>
          )}
          <p>
            {network.max_depth} līmeņi. Līdz 120 mezgliem un 400 saišu
            ierakstiem.
            {network.truncated
              ? " Sasniegts mezglu ierobežojums; izvēršanai atver saistītā uzņēmuma profilu."
              : ""}
          </p>
          {data.notes.map((note, i) => (
            <p key={i}>{note}</p>
          ))}
        </details>
      </div>
    </>
  );
}
