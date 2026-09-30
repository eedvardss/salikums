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
} from "@/lib/network-layout";
import { position, date } from "@/lib/format";

function counted(value: number, singular: string, plural: string) {
  return `${value} ${value % 10 === 1 && value % 100 !== 11 ? singular : plural}`;
}

export default function RelationshipGraph({ id }: { id: string }) {
  return <GraphView key={id} id={id} />;
}

function GraphView({ id }: { id: string }) {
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
  const [error, setError] = useState("");
  const [depth, setDepth] = useState(1);
  const [loading, setLoading] = useState(true);
  const [attempt, setAttempt] = useState(0);
  const [selected, setSelected] = useState<string | null>(null);
  const [allPeople, setAllPeople] = useState(false);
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
        pending = fetch(`/api/v1/companies/${id}/relationships?depth=${level}`)
          .then((r) => {
            if (!r.ok) throw new Error();
            return r.json() as Promise<Network>;
          })
          .then(async (data) => ({
            data,
            layout: await ownershipLayout(
              data,
              root,
              canvasRef.current?.clientWidth || window.innerWidth,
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
    [id, root],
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
  useEffect(() => setAllPeople(false), [selected]);
  const setScale = (scale: number) => {
    const canvas = canvasRef.current;
    const next = Math.max(0.2, Math.min(1.6, scale));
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
        0.2,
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

  const network = data;
  const nodes = new Map(network.nodes.map((n) => [n.id, n]));

  const connections = new Map<string, Network["edges"]>();
  network.edges.forEach((edge) => {
    const key = [edge.source, edge.target].sort().join("|");
    connections.set(key, [...(connections.get(key) || []), edge]);
  });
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
  // These are corroborated shared source identities, never inferred from names.
  const shared = new Map<string, Set<string>>();
  const selectedPeople = new Set(people.map((p) => p.node.id));
  network.edges.forEach((edge) => {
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
      return;
    if (!shared.has(company)) shared.set(company, new Set());
    shared.get(company)!.add(person);
  });
  const choose = async (company: string) => {
    const request = ++selectionRequest.current;
    const next = selected === company ? null : company;
    const nextLayout = await ownershipLayout(
      network,
      root,
      canvasRef.current?.clientWidth,
      next,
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
  const focusCompany = (company: string) => {
    void choose(company);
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
            `${counted(layout.companies.length, "uzņēmums", "uzņēmumi")} · ${counted(network.nodes.length - layout.companies.length, "persona", "personas")}`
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
            disabled={zoom <= 0.2}
            onClick={() => setScale(zoom - 0.15)}
          >
            <Minus size={15} />
          </button>
          <button
            type="button"
            className="network-scale"
            aria-label="Atjaunot 100% mērogu"
            onClick={() => setScale(1)}
          >
            {Math.round(zoom * 100)}%
          </button>
          <button
            type="button"
            aria-label="Tuvināt"
            title="Tuvināt"
            disabled={zoom >= 1.6}
            onClick={() => setScale(zoom + 0.15)}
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
            setScale(zoom + 0.15);
          }
          if (e.key === "-") {
            e.preventDefault();
            setScale(zoom - 0.15);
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
              {layout.paths.map((path) => (
                <path
                  key={path.key}
                  d={path.d}
                  fill="none"
                  stroke={
                    path.source === selected || path.target === selected
                      ? "#528273"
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
                  markerEnd={`url(#${marker})`}
                />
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
            {layout.companies.map((node) => {
              const p = layout.coords.get(node.id)!,
                count = companyPeople(network, node.id).length;
              return (
                <div
                  key={node.id}
                  className={`ownership-card${node.id === root ? " ownership-root" : ""}${selected === node.id ? " is-expanded" : ""}`}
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
                    <Building2 size={17} strokeWidth={1.6} />
                    <span className="ownership-node-label">
                      {companyLabel(node)}
                    </span>
                    <span className="ownership-node-meta">
                      {count > 0 ? (
                        <>
                          <UserRound size={12} />
                          {counted(count, "persona", "personas")}
                        </>
                      ) : (
                        node.registration_number || ""
                      )}
                      <ChevronDown size={12} />
                    </span>
                  </button>
                  {selected === node.id && (
                    <div className="ownership-inline">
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
                          <ul>
                            {(allPeople ? people : people.slice(0, 6)).map(
                              ({ node, edges }) => (
                                <li key={node.id}>
                                  <div>
                                    {entityLink(node)}
                                    <small>
                                      {[
                                        ...new Set(
                                          edges.map((e) => position(e.label)),
                                        ),
                                      ].join(" · ")}
                                    </small>
                                  </div>
                                </li>
                              ),
                            )}
                          </ul>
                          {people.length > 6 && (
                            <button
                              type="button"
                              className="text-button ownership-more"
                              aria-expanded={allPeople}
                              onClick={() => setAllPeople(!allPeople)}
                            >
                              {allPeople
                                ? "Rādīt mazāk"
                                : `Visas personas (${people.length})`}
                              <ChevronDown size={13} />
                            </button>
                          )}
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
                                onClick={() => focusCompany(peer.id)}
                              >
                                <span>
                                  {incoming
                                    ? "Dalībnieks / akcionārs"
                                    : "Dalība uzņēmumā"}
                                </span>
                                <strong>{companyLabel(peer)}</strong>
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
                            {[...shared.entries()].map(([company, persons]) => (
                              <li key={company}>
                                <button
                                  className="text-button"
                                  onClick={() => focusCompany(company)}
                                >
                                  {companyLabel(nodes.get(company)!)}
                                  <ArrowRight size={13} />
                                </button>
                                <small>
                                  {[...persons]
                                    .map((person) => nodes.get(person)!.label)
                                    .join(" · ")}
                                </small>
                              </li>
                            ))}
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
        <details className="network-list">
          <summary>Saistību saraksts</summary>
          <ul className="network-connections">
            {[...connections.entries()].map(([key, edges]) => (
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
            Personas apkopotas pie uzņēmumiem; kopīgas personas nav
            īpašumtiesību saite.
          </p>
          <p>
            Maksimāli {network.max_depth} līmeņi un 120 mezgli vienā grafikā.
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
