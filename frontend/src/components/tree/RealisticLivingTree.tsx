import { useMemo, useState } from "react";
import type { Paper, ResearchDirection, ResearchLandscape } from "../../types/api";
import { computeTreeLayout, type DirectionBranchLayout } from "./treeGeometry";

interface Props {
  landscape: ResearchLandscape;
  papersById: Record<string, Paper>;
  selectedDirectionId: string | null;
  preparedDirectionId: string | null;
  isCachedDemo: boolean;
  growthKey: number;
  theme: "paper" | "midnight";
  onSelectDirection: (direction: ResearchDirection) => void;
  previewNotice: { direction: ResearchDirection; message: string } | null;
  onDismissPreviewNotice: () => void;
  onForceLiveDirection: (direction: ResearchDirection) => void;
  llmConfigured: boolean;
}

const LEAF_SHAPE = "M 0 0 C 5 -6.5 14 -7 20 0 C 14 7 5 6.5 0 0 Z";
const LEAF_VEIN = "M 1.5 0 Q 10 -0.7 18.2 0";

export function RealisticLivingTree({
  landscape,
  papersById,
  selectedDirectionId,
  preparedDirectionId,
  isCachedDemo,
  growthKey,
  theme,
  onSelectDirection,
  previewNotice,
  onDismissPreviewNotice,
  onForceLiveDirection,
  llmConfigured,
}: Props) {
  const layout = useMemo(
    () => computeTreeLayout(landscape.directions, papersById),
    [landscape.directions, papersById]
  );

  const defaultHoverId =
    selectedDirectionId ??
    (isCachedDemo ? preparedDirectionId : null) ??
    landscape.directions[0]?.direction_id ??
    null;

  const [hoveredId, setHoveredId] = useState<string | null>(defaultHoverId);

  const activeBranch: DirectionBranchLayout | undefined =
    layout.branches.find((b) => b.direction.direction_id === hoveredId) ?? layout.branches[0];

  const isMidnight = theme === "midnight";
  const palette = isMidnight
    ? {
        woodDark: "#24322B",
        woodMid: "#3B5246",
        woodLight: "#5D7A6B",
        barkLine: "rgba(18, 28, 24, 0.65)",
        barkHighlight: "rgba(167, 243, 208, 0.22)",
        leafBack: "#0F4C3A",
        leafMid: "#1B7A58",
        leafFront: "#34D399",
        leafVein: "rgba(6, 40, 30, 0.55)",
        amberLeaf: "#FBBF24",
        shadow: "rgba(0, 0, 0, 0.65)",
        pillBg: "rgba(16, 29, 25, 0.90)",
        pillActiveBg: "#34D399",
        pillActiveText: "#052017",
        pillText: "#ECFDF5",
        pillBorder: "rgba(167, 243, 208, 0.28)",
      }
    : {
        woodDark: "#3F3024",
        woodMid: "#624C39",
        woodLight: "#876B52",
        barkLine: "rgba(42, 30, 20, 0.52)",
        barkHighlight: "rgba(235, 220, 198, 0.34)",
        leafBack: "#184E37",
        leafMid: "#2A7250",
        leafFront: "#4C9A6D",
        leafVein: "rgba(235, 250, 240, 0.42)",
        amberLeaf: "#D97706",
        shadow: "rgba(56, 44, 28, 0.18)",
        pillBg: "rgba(255, 253, 248, 0.92)",
        pillActiveBg: "#1B5E46",
        pillActiveText: "#FFFFFF",
        pillText: "#1E1C18",
        pillBorder: "rgba(120, 104, 82, 0.35)",
      };

  const activeDir = activeBranch?.direction;
  const activeRepPapers = (activeDir?.representative_paper_ids ?? [])
    .map((pid) => papersById[pid])
    .filter((p): p is Paper => Boolean(p));

  return (
    <div className="max-w-[1380px] mx-auto px-4 sm:px-6 pb-10 pt-3 anim-fade-up">
      {/* Top Landscape Title Strip */}
      <div className="flex flex-wrap items-end justify-between gap-3 mb-3">
        <div>
          <div className="text-[11px] font-bold uppercase tracking-widest text-[var(--rp-accent)]">
            Stage 2 · Living Literature Canopy
          </div>
          <h1 className="font-serif-editorial text-2xl sm:text-3xl font-bold mt-0.5">
            {landscape.normalized_query.canonical_topic}
          </h1>
          <p className="text-xs sm:text-sm text-[var(--rp-muted)] mt-1 max-w-3xl">
            {landscape.overview}
          </p>
        </div>
        <div className="flex flex-wrap gap-2 text-xs">
          <span className="px-3 py-1 rounded-full bg-[var(--rp-surface)] border border-[var(--rp-border)]">
            {Object.keys(papersById).length} Retrieved Papers
          </span>
          <span className="px-3 py-1 rounded-full bg-[var(--rp-surface)] border border-[var(--rp-border)]">
            {landscape.directions.length} Sub-Directions
          </span>
        </div>
      </div>

      {/* Main Grid: Realistic Tree SVG (Left 8) + Hover Inspection Card (Right 4) */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-center">
        <div className="lg:col-span-8 relative">
          <svg
            key={growthKey}
            viewBox="0 0 980 560"
            className="w-full h-auto select-none overflow-visible"
            role="img"
            aria-label="Realistic living research tree of sub-directions"
          >
            <defs>
              {/* Directional sunlit wood gradient */}
              <linearGradient id={`woodGrad-${growthKey}`} x1="0%" y1="100%" x2="100%" y2="0%">
                <stop offset="0%" stopColor={palette.woodDark} />
                <stop offset="52%" stopColor={palette.woodMid} />
                <stop offset="100%" stopColor={palette.woodLight} />
              </linearGradient>

              <radialGradient id={`groundShadow-${growthKey}`} cx="50%" cy="50%" r="50%">
                <stop offset="0%" stopColor={palette.shadow} />
                <stop offset="100%" stopColor="transparent" />
              </radialGradient>

              <filter id={`sunlitGlow-${growthKey}`} x="-20%" y="-20%" width="140%" height="140%">
                <feDropShadow
                  dx="0"
                  dy="0"
                  stdDeviation="5"
                  floodColor={isMidnight ? "#34D399" : "#D99B43"}
                  floodOpacity={isMidnight ? "0.42" : "0.35"}
                />
              </filter>

              <filter id={`barkFilter-${growthKey}`} x="-10%" y="-10%" width="120%" height="120%">
                <feTurbulence type="fractalNoise" baseFrequency="0.06 0.25" numOctaves="2" result="noise" />
                <feDisplacementMap in="SourceGraphic" in2="noise" scale="1.6" xChannelSelector="R" yChannelSelector="G" />
              </filter>

              {/* Animated Trunk Growth Mask */}
              <mask id={`trunkMask-${growthKey}`}>
                <path
                  d={layout.trunkCenterPath}
                  fill="none"
                  stroke="#FFFFFF"
                  strokeWidth="84"
                  strokeLinecap="round"
                  className="anim-mask-grow"
                  style={
                    {
                      "--mask-len": `${layout.trunkLength}`,
                      "--grow-dur": "0.68s",
                      "--grow-delay": "0s",
                    } as React.CSSProperties
                  }
                />
                {layout.roots.map((root, rIdx) => (
                  <path
                    key={`rmask-${rIdx}`}
                    d={root.centerPath}
                    fill="none"
                    stroke="#FFFFFF"
                    strokeWidth={root.startWidth * 2}
                    strokeLinecap="round"
                    className="anim-mask-grow"
                    style={
                      {
                        "--mask-len": `${root.length}`,
                        "--grow-dur": "0.52s",
                        "--grow-delay": "0.08s",
                      } as React.CSSProperties
                    }
                  />
                ))}
              </mask>

              {/* Per-Branch Organic Growth Masks */}
              {layout.branches.map((branch) => (
                <mask key={`bmask-${branch.direction.direction_id}`} id={`bmask-${growthKey}-${branch.direction.direction_id}`}>
                  <path
                    d={branch.boughCenterPath}
                    fill="none"
                    stroke="#FFFFFF"
                    strokeWidth="44"
                    strokeLinecap="round"
                    className="anim-mask-grow"
                    style={
                      {
                        "--mask-len": `${branch.boughLength}`,
                        "--grow-dur": "0.72s",
                        "--grow-delay": `${branch.growDelaySec}s`,
                      } as React.CSSProperties
                    }
                  />
                  {branch.twigs.map((twig, tIdx) => (
                    <path
                      key={`tmask-${tIdx}`}
                      d={twig.centerPath}
                      fill="none"
                      stroke="#FFFFFF"
                      strokeWidth={twig.startWidth * 2}
                      strokeLinecap="round"
                      className="anim-mask-grow"
                      style={
                        {
                          "--mask-len": `${twig.length}`,
                          "--grow-dur": "0.46s",
                          "--grow-delay": `${branch.growDelaySec + 0.34 + tIdx * 0.08}s`,
                        } as React.CSSProperties
                      }
                    />
                  ))}
                </mask>
              ))}
            </defs>

            {/* Atmospheric Ground Shadow */}
            <ellipse cx="490" cy="496" rx="235" ry="30" fill={`url(#groundShadow-${growthKey})`} />

            {/* Volumetric Trunk + Spreading Roots */}
            <g mask={`url(#trunkMask-${growthKey})`} filter={`url(#barkFilter-${growthKey})`}>
              {layout.roots.map((root, rIdx) => (
                <path key={`root-${rIdx}`} d={root.woodPath} fill={`url(#woodGrad-${growthKey})`} />
              ))}
              <path d={layout.trunkWoodPath} fill={`url(#woodGrad-${growthKey})`} />
              {layout.trunkBarkLines.map((line, bIdx) => (
                <path
                  key={`tbark-${bIdx}`}
                  d={line}
                  fill="none"
                  stroke={bIdx % 2 === 0 ? palette.barkLine : palette.barkHighlight}
                  strokeWidth={bIdx % 2 === 0 ? 1.5 : 1.1}
                  strokeLinecap="round"
                />
              ))}
            </g>

            {/* 3-5 Organic Direction Branches + Realistic Layered Foliage */}
            {layout.branches.map((branch) => {
              const dirId = branch.direction.direction_id;
              const isHovered = hoveredId === dirId;
              const dimOthers = hoveredId !== null && !isHovered;
              const isPrepared = isCachedDemo && dirId === preparedDirectionId;

              return (
                <g
                  key={dirId}
                  onMouseEnter={() => setHoveredId(dirId)}
                  onFocus={() => setHoveredId(dirId)}
                  onClick={() => onSelectDirection(branch.direction)}
                  className="cursor-pointer transition-opacity duration-300"
                  style={{
                    opacity: dimOthers ? 0.32 : 1,
                    filter: isHovered ? `url(#sunlitGlow-${growthKey})` : "none",
                  }}
                >
                  {/* Wide invisible hit zone so hovering a branch feels effortless */}
                  <path
                    d={branch.boughCenterPath}
                    fill="none"
                    stroke="transparent"
                    strokeWidth="48"
                    strokeLinecap="round"
                  />

                  {/* Volumetric Bough & Secondary Woody Twigs */}
                  <g mask={`url(#bmask-${growthKey}-${dirId})`}>
                    <path d={branch.boughWoodPath} fill={`url(#woodGrad-${growthKey})`} />
                    {branch.twigs.map((twig, tIdx) => (
                      <path key={`twig-${tIdx}`} d={twig.woodPath} fill={`url(#woodGrad-${growthKey})`} />
                    ))}
                    {branch.barkLines.map((line, bIdx) => (
                      <path
                        key={`bbark-${bIdx}`}
                        d={line}
                        fill="none"
                        stroke={bIdx === 0 ? palette.barkLine : palette.barkHighlight}
                        strokeWidth={1.15}
                        strokeLinecap="round"
                      />
                    ))}
                  </g>

                  {/* Multi-layered Realistic Botanical Foliage Cluster */}
                  <g
                    className="anim-foliage-bloom"
                    style={{ "--bloom-delay": `${branch.bloomDelaySec}s` } as React.CSSProperties}
                  >
                    {branch.leaves.map((leaf, lIdx) => {
                      const fill = leaf.amberBud
                        ? palette.amberLeaf
                        : leaf.layer === 0
                        ? palette.leafBack
                        : leaf.layer === 1
                        ? palette.leafMid
                        : palette.leafFront;
                      return (
                        <g
                          key={`leaf-${lIdx}`}
                          transform={`translate(${leaf.x.toFixed(1)}, ${leaf.y.toFixed(1)}) rotate(${leaf.angle.toFixed(1)}) scale(${leaf.scale.toFixed(2)})`}
                        >
                          <g
                            className="anim-leaf-sway"
                            style={
                              {
                                "--sway-dur": `${leaf.swayDur.toFixed(2)}s`,
                                "--sway-delay": `${leaf.swayDelay.toFixed(2)}s`,
                              } as React.CSSProperties
                            }
                          >
                            <path d={LEAF_SHAPE} fill={fill} opacity={leaf.layer === 0 ? 0.88 : 0.96} />
                            <path d={LEAF_VEIN} fill="none" stroke={palette.leafVein} strokeWidth="0.7" />
                          </g>
                        </g>
                      );
                    })}
                  </g>

                  {/* Branch Crown Nameplate (outer SVG position isolated from inner CSS animation) */}
                  <g transform={`translate(${branch.badgeX}, ${branch.badgeY})`}>
                    {/* Show the full direction name on hover, since long names are truncated below */}
                    <title>{branch.direction.name}</title>
                    <g
                      className="anim-badge-appear"
                      style={{ "--bloom-delay": `${branch.bloomDelaySec + 0.15}s` } as React.CSSProperties}
                    >
                      <rect
                        x="-96"
                        y="-20"
                        width="192"
                        height="38"
                        rx="19"
                        fill={isHovered ? palette.pillActiveBg : palette.pillBg}
                        stroke={isHovered ? palette.pillActiveBg : palette.pillBorder}
                        strokeWidth="1.4"
                      />
                      <text
                        x="0"
                        y="-3"
                        textAnchor="middle"
                        dominantBaseline="central"
                        fontFamily="Inter, sans-serif"
                        fontSize="12"
                        fontWeight="700"
                        fill={isHovered ? palette.pillActiveText : palette.pillText}
                      >
                        {branch.direction.name.length > 24
                          ? `${branch.direction.name.slice(0, 22)}…`
                          : branch.direction.name}
                      </text>
                      <text
                        x="0"
                        y="11"
                        textAnchor="middle"
                        dominantBaseline="central"
                        fontFamily="Inter, sans-serif"
                        fontSize="9.5"
                        fontWeight="600"
                        fill={isHovered ? palette.pillActiveText : isMidnight ? "#93AFA4" : "#655D51"}
                        opacity={isHovered ? 0.92 : 1}
                      >
                        {isPrepared
                          ? `${branch.repCount} key papers · Offline Ready`
                          : `${branch.repCount} papers`}
                      </text>
                    </g>
                  </g>
                </g>
              );
            })}

            {/* Root Trunk Label */}
            <g transform="translate(490, 514)">
              <rect
                x="-168"
                y="-17"
                width="336"
                height="34"
                rx="17"
                fill={palette.pillBg}
                stroke={palette.woodMid}
                strokeWidth="1.6"
              />
              <text
                x="0"
                y="0"
                textAnchor="middle"
                dominantBaseline="central"
                fontFamily="Georgia, serif"
                fontSize="12.5"
                fontWeight="700"
                fill={palette.pillText}
              >
                Trunk: {landscape.topic.length > 32 ? `${landscape.topic.slice(0, 30)}…` : landscape.topic}
              </text>
            </g>
          </svg>
        </div>

        {/* Anchored Branch Hover Detail Card */}
        <div className="lg:col-span-4 space-y-3">
          {activeDir && activeBranch && (
            <div
              className="rounded-2xl p-5 border backdrop-blur-md space-y-3.5 transition-all"
              style={{
                backgroundColor: "var(--rp-surface)",
                borderColor: "var(--rp-border-strong)",
                boxShadow: "var(--rp-shadow)",
              }}
            >
              <div className="flex items-start justify-between gap-2">
                <div>
                  <div className="text-[11px] font-bold uppercase tracking-wider text-[var(--rp-accent)]">
                    {isCachedDemo && activeDir.direction_id === preparedDirectionId
                      ? "Branch · Full Offline Demo Ready"
                      : "Direction Branch Preview"}
                  </div>
                  <h2 className="font-serif-editorial text-xl font-bold mt-0.5">
                    {activeDir.name}
                  </h2>
                </div>
                <span className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-[var(--rp-accent-soft)] text-[var(--rp-accent)] border border-[var(--rp-border-strong)]">
                  {activeBranch.repCount} Key Papers
                </span>
              </div>

              <p className="text-sm leading-relaxed text-[var(--rp-ink)]">{activeDir.summary}</p>

              <div className="p-3 rounded-xl bg-[var(--rp-surface-muted)] border border-[var(--rp-border)] text-xs text-[var(--rp-muted)] leading-relaxed">
                <strong className="text-[var(--rp-ink)]">Why it matters: </strong>
                {activeDir.rationale}
              </div>

              <div className="space-y-1.5">
                <div className="text-[11px] font-bold uppercase tracking-wider text-[var(--rp-muted)]">
                  Representative Leaves
                </div>
                {activeRepPapers.map((paper) => (
                  <div key={paper.paper_id} className="flex items-center justify-between gap-2 text-xs">
                    <span className="truncate text-[var(--rp-ink)]">
                      • {paper.title} {paper.year ? `(${paper.year})` : ""}
                    </span>
                    <span
                      className="shrink-0 w-2.5 h-2.5 rounded-full"
                      style={{
                        backgroundColor:
                          paper.evidence_level === "full_text" ? "var(--rp-green-fg)" : "var(--rp-amber-fg)",
                      }}
                      title={paper.evidence_level}
                    />
                  </div>
                ))}
              </div>

              <button
                type="button"
                onClick={() => onSelectDirection(activeDir)}
                className="w-full py-2.5 px-4 rounded-xl text-xs font-bold cursor-pointer transition-opacity hover:opacity-90"
                style={{
                  backgroundColor: "var(--rp-accent)",
                  color: "var(--rp-accent-fg)",
                }}
              >
                Click Branch to Enter Deep Reading →
              </button>
            </div>
          )}

          {/* Unprepared Cached Direction Graceful Notice */}
          {previewNotice && (
            <div
              className="rounded-2xl p-4 border space-y-2.5 text-xs anim-fade-up"
              style={{
                backgroundColor: "var(--rp-amber-bg)",
                borderColor: "var(--rp-amber-bd)",
                color: "var(--rp-amber-fg)",
              }}
            >
              <div className="font-bold">Offline Preview: {previewNotice.direction.name}</div>
              <p className="leading-relaxed">{previewNotice.message}</p>
              <div className="flex flex-wrap gap-2">
                {preparedDirectionId && (
                  <button
                    type="button"
                    onClick={() => {
                      const target = landscape.directions.find((d) => d.direction_id === preparedDirectionId);
                      if (target) onSelectDirection(target);
                    }}
                    className="px-3 py-1.5 rounded-lg font-semibold cursor-pointer"
                    style={{ backgroundColor: "var(--rp-accent)", color: "var(--rp-accent-fg)" }}
                  >
                    Open Adaptive Retrieval (Offline)
                  </button>
                )}
                {llmConfigured && (
                  <button
                    type="button"
                    onClick={() => onForceLiveDirection(previewNotice.direction)}
                    className="px-3 py-1.5 rounded-lg font-semibold border cursor-pointer bg-[var(--rp-surface-solid)] text-[var(--rp-ink)] border-[var(--rp-border)]"
                  >
                    Acquire Live Now
                  </button>
                )}
                <button
                  type="button"
                  onClick={onDismissPreviewNotice}
                  className="px-2.5 py-1.5 rounded-lg font-semibold cursor-pointer underline"
                >
                  Dismiss
                </button>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
