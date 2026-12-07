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

const LEAF_SHAPE = "M 0 0 L 4 -2 L 6 -5 L 9 -3.5 L 13 -7 L 16 -4 L 23 0 L 16 4 L 13 7 L 9 3.5 L 6 5 L 4 2 Z";
const LEAF_VEIN = "M 1 0 Q 12 -0.8 22 0 M 8 -1 L 12 -4 M 12 1 L 16 4";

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
        woodDark: "#7294c5",
        woodMid: "#a8c1e4",
        woodLight: "#d8e6f8",
        barkLine: "rgba(7, 25, 55, 0.86)",
        barkHighlight: "rgba(245, 250, 255, 0.82)",
        leafBack: "#203e69",
        leafMid: "#365b8c",
        leafFront: "#7294c5",
        leafVein: "rgba(232, 242, 255, 0.85)",
        amberLeaf: "#dfad69",
        shadow: "rgba(0, 0, 0, 0.65)",
        pillBg: "rgba(20, 33, 56, 0.93)",
        pillActiveBg: "#8BADFF",
        pillActiveText: "#102147",
        pillText: "#F4F7FF",
        pillBorder: "rgba(181, 202, 242, 0.28)",
      }
    : {
        woodDark: "#263b5a",
        woodMid: "#466287",
        woodLight: "#728faf",
        barkLine: "rgba(10, 28, 52, 0.82)",
        barkHighlight: "rgba(255, 255, 255, 0.7)",
        leafBack: "#839fbe",
        leafMid: "#a5bad2",
        leafFront: "#c2d0df",
        leafVein: "rgba(25, 50, 82, 0.78)",
        amberLeaf: "#dfad69",
        shadow: "rgba(35, 57, 91, 0.14)",
        pillBg: "rgba(255, 255, 255, 0.94)",
        pillActiveBg: "#214FBD",
        pillActiveText: "#FFFFFF",
        pillText: "#152034",
        pillBorder: "rgba(28, 48, 78, 0.25)",
      };

  const activeDir = activeBranch?.direction;
  const activeRepPapers = (activeDir?.representative_paper_ids ?? [])
    .map((pid) => papersById[pid])
    .filter((p): p is Paper => Boolean(p));

  return (
    <div className="rp-tree-stage max-w-[1380px] mx-auto px-4 sm:px-6 pb-10 pt-8 anim-fade-up">
      {/* Editorial title and compact result count */}
      <div className="flex flex-wrap items-end justify-between gap-3 mb-3">
        <div>
          <div className="text-[11px] font-bold uppercase tracking-widest text-[var(--rp-accent)]">Research directions</div>
          <h1 className="font-serif-editorial text-3xl sm:text-5xl font-medium mt-2 tracking-tight">
            {landscape.normalized_query.canonical_topic}
          </h1>
          <p className="text-xs sm:text-sm text-[var(--rp-muted)] mt-1 max-w-3xl">
            {landscape.overview}
          </p>
        </div>
        <p className="text-xs text-[var(--rp-muted)]">{Object.keys(papersById).length} papers / {landscape.directions.length} directions</p>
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
                  floodColor={isMidnight ? "#8BADFF" : "#6B9DE5"}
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

            {/* A faint botanical plate baseline anchors the specimen. */}
            <path d="M 382 510 Q 490 516 598 510" fill="none" stroke={palette.woodLight} strokeWidth="0.8" opacity="0.55" />

            {/* Volumetric Trunk + Spreading Roots */}
            <g mask={`url(#trunkMask-${growthKey})`} filter={`url(#barkFilter-${growthKey})`}>
              {layout.roots.map((root, rIdx) => (
                <path key={`root-${rIdx}`} d={root.woodPath} fill={`url(#woodGrad-${growthKey})`} stroke={palette.barkLine} strokeWidth="0.65" />
              ))}
              <path d={layout.trunkWoodPath} fill={`url(#woodGrad-${growthKey})`} stroke={palette.barkLine} strokeWidth="1.3" />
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
                    opacity: dimOthers ? 0.56 : 1,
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
                    <path d={branch.boughWoodPath} fill={`url(#woodGrad-${growthKey})`} stroke={palette.barkLine} strokeWidth="1.2" />
                    {branch.twigs.map((twig, tIdx) => (
                      <path key={`twig-${tIdx}`} d={twig.woodPath} fill={`url(#woodGrad-${growthKey})`} stroke={palette.barkLine} strokeWidth="0.8" />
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
                            <path d={LEAF_SHAPE} fill={fill} stroke={palette.barkLine} strokeWidth="0.8" opacity={leaf.layer === 0 ? 0.88 : 0.96} />
                            <path d={LEAF_VEIN} fill="none" stroke={palette.leafVein} strokeWidth="0.7" />
                          </g>
                        </g>
                      );
                    })}
                  </g>

                  {/* Botanical atlas callout: joint, leader line, number and direction. */}
                  <g>
                    <g
                      className="anim-badge-appear"
                      style={{ "--bloom-delay": `${branch.bloomDelaySec + 0.15}s` } as React.CSSProperties}
                    >
                      <circle cx={branch.tipX} cy={branch.tipY} r="4.5" fill={isHovered ? palette.pillActiveBg : palette.pillBg} stroke={palette.woodLight} strokeWidth="1.2" />
                      <path d={`M ${branch.tipX} ${branch.tipY} L ${branch.badgeX} ${branch.badgeY + 9} L ${branch.badgeX + (branch.badgeAnchor === "right" ? -14 : 14)} ${branch.badgeY + 9}`} fill="none" stroke={palette.woodLight} strokeWidth="0.9" opacity="0.85" />
                      <text
                        x={branch.badgeX}
                        y={branch.badgeY}
                        textAnchor={branch.badgeAnchor === "right" ? "end" : "start"}
                        fontFamily="ui-monospace, SFMono-Regular, Menlo, monospace"
                        fontSize="11"
                        letterSpacing="0.5"
                        fontWeight={isHovered ? "700" : "500"}
                        fill={palette.pillText}
                      >
                        {`${String(branch.index + 1).padStart(2, "0")} / ${branch.direction.name.length > 20
                          ? `${branch.direction.name.slice(0, 19)}…`
                          : branch.direction.name}`}
                      </text>
                      <text
                        x={branch.badgeX}
                        y={branch.badgeY + 23}
                        textAnchor={branch.badgeAnchor === "right" ? "end" : "start"}
                        fontFamily="ui-monospace, SFMono-Regular, Menlo, monospace"
                        fontSize="10"
                        fill={isMidnight ? "#a9c1df" : "#53647b"}
                      >
                        {isPrepared
                          ? `${branch.repCount} papers · offline ready`
                          : `${branch.repCount} papers`}
                      </text>
                    </g>
                  </g>
                </g>
              );
            })}

            <text x="705" y="517" fontFamily="ui-monospace, SFMono-Regular, Menlo, monospace" fontSize="10" letterSpacing="1.1" fill={palette.woodLight}>FIG. 01 / RESEARCH CANOPY</text>
          </svg>
        </div>

        {/* Anchored Branch Hover Detail Card */}
        <div className="lg:col-span-4 space-y-3">
          {activeDir && activeBranch && (
            <div
              className="rp-direction-detail p-5 border backdrop-blur-md space-y-3.5 transition-all"
              style={{
                backgroundColor: "var(--rp-surface)",
                borderColor: "var(--rp-border-strong)",
                boxShadow: "var(--rp-shadow)",
              }}
            >
              <div className="flex items-start justify-between gap-2">
                <div>
                  <div className="text-[11px] font-bold uppercase tracking-wider text-[var(--rp-accent)]">Selected direction</div>
                  <h2 className="font-serif-editorial text-xl font-bold mt-0.5">
                    {activeDir.name}
                  </h2>
                </div>
                <span className="text-xs text-[var(--rp-muted)]">{activeBranch.repCount} key papers</span>
              </div>

              <p className="text-sm leading-relaxed text-[var(--rp-ink)]">{activeDir.summary}</p>

              <p className="text-xs text-[var(--rp-muted)] leading-relaxed">{activeDir.rationale}</p>

              <div className="space-y-1.5">
                <div className="text-[11px] font-bold uppercase tracking-wider text-[var(--rp-muted)]">
                  Key papers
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
                Read this direction →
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
