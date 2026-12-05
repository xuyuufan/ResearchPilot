import type { Paper, ResearchDirection } from "../../types/api";

export interface Point {
  x: number;
  y: number;
}

export interface CubicCurve {
  p0: Point;
  c1: Point;
  c2: Point;
  p1: Point;
}

export interface LeafNode {
  x: number;
  y: number;
  angle: number;
  scale: number;
  layer: 0 | 1 | 2;
  amberBud: boolean;
  swayDur: number;
  swayDelay: number;
}

export interface TwigSegment {
  woodPath: string;
  centerPath: string;
  length: number;
  startWidth: number;
}

export interface DirectionBranchLayout {
  direction: ResearchDirection;
  index: number;
  boughWoodPath: string;
  boughCenterPath: string;
  boughLength: number;
  barkLines: string[];
  twigs: TwigSegment[];
  leaves: LeafNode[];
  badgeX: number;
  badgeY: number;
  badgeAnchor: "left" | "center" | "right";
  growDelaySec: number;
  bloomDelaySec: number;
  hasMissingPdf: boolean;
  fullCount: number;
  repCount: number;
}

export interface LivingTreeLayout {
  trunkWoodPath: string;
  trunkCenterPath: string;
  trunkLength: number;
  trunkBarkLines: string[];
  roots: TwigSegment[];
  branches: DirectionBranchLayout[];
}

function evalBezier(curve: CubicCurve, t: number): Point {
  const mt = 1 - t;
  const mt2 = mt * mt;
  const t2 = t * t;
  return {
    x:
      mt2 * mt * curve.p0.x +
      3 * mt2 * t * curve.c1.x +
      3 * mt * t2 * curve.c2.x +
      t2 * t * curve.p1.x,
    y:
      mt2 * mt * curve.p0.y +
      3 * mt2 * t * curve.c1.y +
      3 * mt * t2 * curve.c2.y +
      t2 * t * curve.p1.y,
  };
}

function evalTangent(curve: CubicCurve, t: number): Point {
  const mt = 1 - t;
  const dx =
    3 * mt * mt * (curve.c1.x - curve.p0.x) +
    6 * mt * t * (curve.c2.x - curve.c1.x) +
    3 * t * t * (curve.p1.x - curve.c2.x);
  const dy =
    3 * mt * mt * (curve.c1.y - curve.p0.y) +
    6 * mt * t * (curve.c2.y - curve.c1.y) +
    3 * t * t * (curve.p1.y - curve.c2.y);
  const len = Math.hypot(dx, dy) || 1;
  return { x: dx / len, y: dy / len };
}

function curveLength(curve: CubicCurve): number {
  let total = 0;
  let prev = curve.p0;
  for (let i = 1; i <= 20; i += 1) {
    const pt = evalBezier(curve, i / 20);
    total += Math.hypot(pt.x - prev.x, pt.y - prev.y);
    prev = pt;
  }
  return Math.ceil(total) + 20;
}

function toCenterSvgPath(c: CubicCurve): string {
  return `M ${c.p0.x.toFixed(1)} ${c.p0.y.toFixed(1)} C ${c.c1.x.toFixed(1)} ${c.c1.y.toFixed(1)}, ${c.c2.x.toFixed(1)} ${c.c2.y.toFixed(1)}, ${c.p1.x.toFixed(1)} ${c.p1.y.toFixed(1)}`;
}

function buildTaperedWoodPath(
  curve: CubicCurve,
  rStart: number,
  rEnd: number,
  flareBase = false
): string {
  const steps = 26;
  const leftPts: Point[] = [];
  const rightPts: Point[] = [];

  for (let i = 0; i <= steps; i += 1) {
    const t = i / steps;
    const p = evalBezier(curve, t);
    const tan = evalTangent(curve, t);
    const nx = -tan.y;
    const ny = tan.x;
    const baseRadius = rStart * Math.pow(1 - t, 0.72) + rEnd * t;
    const knotWave = Math.sin(t * Math.PI * 3.1) * (rStart * 0.045) * (1 - t);
    const flare = flareBase && t < 0.2 ? Math.pow((0.2 - t) / 0.2, 1.8) * (rStart * 0.52) : 0;
    const radius = Math.max(1.2, baseRadius + knotWave + flare);
    leftPts.push({ x: p.x + nx * radius, y: p.y + ny * radius });
    rightPts.push({ x: p.x - nx * radius, y: p.y - ny * radius });
  }

  const forward = leftPts
    .map((pt, idx) => `${idx === 0 ? "M" : "L"} ${pt.x.toFixed(1)} ${pt.y.toFixed(1)}`)
    .join(" ");
  const backward = [...rightPts]
    .reverse()
    .map((pt) => `L ${pt.x.toFixed(1)} ${pt.y.toFixed(1)}`)
    .join(" ");
  return `${forward} ${backward} Z`;
}

function buildBarkLines(curve: CubicCurve, rStart: number, rEnd: number, offsets: number[]): string[] {
  return offsets.map((offsetRatio, idx) => {
    const tStart = 0.08 + (idx % 2) * 0.08;
    const tEnd = 0.78 - (idx % 3) * 0.09;
    const pts: string[] = [];
    for (let i = 0; i <= 12; i += 1) {
      const t = tStart + ((tEnd - tStart) * i) / 12;
      const p = evalBezier(curve, t);
      const tan = evalTangent(curve, t);
      const nx = -tan.y;
      const ny = tan.x;
      const radius = (rStart * Math.pow(1 - t, 0.72) + rEnd * t) * offsetRatio;
      pts.push(`${i === 0 ? "M" : "L"} ${(p.x + nx * radius).toFixed(1)} ${(p.y + ny * radius).toFixed(1)}`);
    }
    return pts.join(" ");
  });
}

function seededRand(seed: number): () => number {
  let state = (seed + 1) * 9301 + 49297;
  return () => {
    state = (state * 9301 + 49297) % 233280;
    return state / 233280;
  };
}

interface BranchGeometrySpec {
  p0: Point;
  c1: Point;
  c2: Point;
  p1: Point;
  rStart: number;
  rEnd: number;
  badgeX: number;
  badgeY: number;
  badgeAnchor: "left" | "center" | "right";
  twigs: Array<{ origin: Point; end: Point; rStart: number }>;
}

function clamp(val: number, min: number, max: number): number {
  return Math.max(min, Math.min(max, val));
}

function generateDynamicBranches(count: number): BranchGeometrySpec[] {
  if (count <= 0) return [];

  const halfSpanDeg = count === 1 ? 0 : Math.min(73, 24 + (count - 1) * 11.5);
  const specs: BranchGeometrySpec[] = [];

  for (let idx = 0; idx < count; idx += 1) {
    const u = count === 1 ? 0 : (idx / (count - 1)) * 2 - 1;
    const angleDeg = count === 1 ? -86 : -90 + u * halfSpanDeg;
    const angleRad = (angleDeg * Math.PI) / 180;
    const ux = Math.cos(angleRad);
    const uy = Math.sin(angleRad);
    const nx = -uy;

    // Stagger fork attachments symmetrically from crown apex down upper trunk
    const p0: Point = {
      x: 490 + u * 8,
      y: 296 + Math.abs(u) * 32,
    };

    // Alternate reach subtly when dense so neighboring leaf crowns breathe naturally
    const tierStagger = count >= 5 ? (idx % 2 === 0 ? 18 : -18) : 0;
    const reach = 196 + Math.abs(u) * 124 + tierStagger;

    const p1: Point = {
      x: clamp(p0.x + ux * reach, 114, 866),
      y: clamp(p0.y + uy * reach, 88, 258),
    };

    // Organic woody arch: slight lateral ease near fork, lifting toward tip
    const spanX = p1.x - p0.x;
    const spanY = p1.y - p0.y;
    const archSide = u === 0 ? 0.04 : Math.sign(u);
    const c1: Point = {
      x: p0.x + spanX * 0.28 + nx * (archSide * 10),
      y: p0.y + spanY * 0.42 - Math.abs(u) * 16,
    };
    const c2: Point = {
      x: p0.x + spanX * 0.68 - nx * (archSide * 8),
      y: p0.y + spanY * 0.72 + Math.abs(u) * 14,
    };

    const curve: CubicCurve = { p0, c1, c2, p1 };
    const twigFractions = count <= 4 ? [0.35, 0.58, 0.77] : [0.38, 0.68];
    const sideSignBase = u < 0 ? -1 : 1;

    const twigs = twigFractions.map((t, tIdx) => {
      const origin = evalBezier(curve, t);
      const tan = evalTangent(curve, t);
      const tnx = -tan.y;
      const tny = tan.x;
      const side = (tIdx % 2 === 0 ? 1 : -1) * sideSignBase;
      const twigLen = (count <= 4 ? 76 : 64) - tIdx * 8;
      // Blend outward normal + forward tangent upward so twigs look organically pruned
      const dirX = clamp(tan.x * 0.55 + tnx * side * 0.78, -1, 1);
      const dirY = clamp(tan.y * 0.55 + tny * side * 0.65 - 0.22, -1, 0.35);
      const norm = Math.hypot(dirX, dirY) || 1;
      const end: Point = {
        x: clamp(origin.x + (dirX / norm) * twigLen, 54, 926),
        y: clamp(origin.y + (dirY / norm) * twigLen, 48, 320),
      };
      return {
        origin,
        end,
        rStart: Math.max(3.4, (count <= 4 ? 5.8 : 5.0) - tIdx * 0.8),
      };
    });

    const scaleWeight = count <= 4 ? 13.5 : Math.max(10.5, 13.5 - (count - 4) * 0.65);
    const badgeX = clamp(p1.x + ux * 32, 108, 872);
    const badgeY = clamp(p1.y - 52 + Math.abs(u) * 14 + (count >= 5 && idx % 2 === 1 ? 26 : 0), 34, 242);

    specs.push({
      p0,
      c1,
      c2,
      p1,
      rStart: scaleWeight - Math.abs(u) * 1.1,
      rEnd: 2.7,
      badgeX,
      badgeY,
      badgeAnchor: u < -0.25 ? "right" : u > 0.25 ? "left" : "center",
      twigs,
    });
  }

  // Pairwise pill collision solver so nameplates (192x38) never overlap for any N
  const minDx = 200;
  const minDy = 44;
  for (let iter = 0; iter < 18; iter += 1) {
    for (let i = 0; i < specs.length; i += 1) {
      for (let j = i + 1; j < specs.length; j += 1) {
        const a = specs[i];
        const b = specs[j];
        const dx = b.badgeX - a.badgeX;
        const dy = b.badgeY - a.badgeY;
        if (Math.abs(dx) < minDx && Math.abs(dy) < minDy) {
          const pushY = (minDy - Math.abs(dy)) * 0.52;
          const signY = dy >= 0 ? 1 : -1;
          a.badgeY = clamp(a.badgeY - signY * pushY, 34, 248);
          b.badgeY = clamp(b.badgeY + signY * pushY, 34, 248);

          const pushX = (minDx - Math.abs(dx)) * 0.24;
          const signX = dx >= 0 ? 1 : -1;
          a.badgeX = clamp(a.badgeX - signX * pushX, 108, 872);
          b.badgeX = clamp(b.badgeX + signX * pushX, 108, 872);
        }
      }
    }
  }

  return specs;
}

export function computeTreeLayout(
  directions: ResearchDirection[],
  papersById: Record<string, Paper>
): LivingTreeLayout {
  const trunkCurve: CubicCurve = {
    p0: { x: 490, y: 486 },
    c1: { x: 484, y: 426 },
    c2: { x: 496, y: 365 },
    p1: { x: 490, y: 294 },
  };

  const rootCurves: CubicCurve[] = [
    { p0: { x: 472, y: 478 }, c1: { x: 438, y: 488 }, c2: { x: 404, y: 494 }, p1: { x: 366, y: 496 } },
    { p0: { x: 478, y: 482 }, c1: { x: 454, y: 496 }, c2: { x: 432, y: 504 }, p1: { x: 408, y: 506 } },
    { p0: { x: 490, y: 484 }, c1: { x: 490, y: 498 }, c2: { x: 492, y: 506 }, p1: { x: 494, y: 510 } },
    { p0: { x: 502, y: 482 }, c1: { x: 526, y: 496 }, c2: { x: 548, y: 504 }, p1: { x: 572, y: 506 } },
    { p0: { x: 508, y: 478 }, c1: { x: 542, y: 488 }, c2: { x: 576, y: 494 }, p1: { x: 614, y: 496 } },
  ];

  const roots: TwigSegment[] = rootCurves.map((rc, i) => ({
    woodPath: buildTaperedWoodPath(rc, i === 2 ? 7 : 8.5, 1.4, false),
    centerPath: toCenterSvgPath(rc),
    length: curveLength(rc),
    startWidth: 18,
  }));

  const branchSpecs = generateDynamicBranches(directions.length);
  const branches: DirectionBranchLayout[] = directions.map((dir, idx) => {
    const spec = branchSpecs[idx];
    const boughCurve: CubicCurve = { p0: spec.p0, c1: spec.c1, c2: spec.c2, p1: spec.p1 };
    const rand = seededRand((idx + 1) * 137 + dir.name.length);

    const twigs: TwigSegment[] = [];
    const foliageAnchors: Array<{ x: number; y: number; spread: number }> = [
      { x: spec.p1.x, y: spec.p1.y, spread: directions.length > 5 ? 28 : 34 },
    ];

    spec.twigs.forEach((tw) => {
      const dx = tw.end.x - tw.origin.x;
      const dy = tw.end.y - tw.origin.y;
      const twigCurve: CubicCurve = {
        p0: tw.origin,
        c1: { x: tw.origin.x + dx * 0.45, y: tw.origin.y + dy * 0.18 },
        c2: { x: tw.origin.x + dx * 0.72, y: tw.origin.y + dy * 0.85 },
        p1: tw.end,
      };
      twigs.push({
        woodPath: buildTaperedWoodPath(twigCurve, tw.rStart, 1.3),
        centerPath: toCenterSvgPath(twigCurve),
        length: curveLength(twigCurve),
        startWidth: tw.rStart * 2.4,
      });
      foliageAnchors.push({ x: tw.end.x, y: tw.end.y, spread: directions.length > 5 ? 24 : 28 });
      foliageAnchors.push({
        x: tw.origin.x + dx * 0.65,
        y: tw.origin.y + dy * 0.65,
        spread: directions.length > 5 ? 18 : 22,
      });
    });

    const repPapers = dir.representative_paper_ids
      .map((pid) => papersById[pid])
      .filter((p): p is Paper => Boolean(p));
    const fullCount = repPapers.filter((p) => p.evidence_level === "full_text").length;
    const hasMissingPdf = repPapers.some((p) => p.evidence_level !== "full_text");

    const leaves: LeafNode[] = [];
    foliageAnchors.forEach((anchor, aIdx) => {
      const clusterCount = aIdx === 0 ? 14 : 9;
      for (let k = 0; k < clusterCount; k += 1) {
        const theta = rand() * Math.PI * 2;
        const dist = (0.2 + rand() * 0.85) * anchor.spread;
        const lx = anchor.x + Math.cos(theta) * dist;
        const ly = anchor.y + Math.sin(theta) * dist * 0.78;
        const layer = (k % 3) as 0 | 1 | 2;
        const amberBud = hasMissingPdf && layer === 2 && k === 2 && aIdx <= 1;
        leaves.push({
          x: lx,
          y: ly,
          angle: (theta * 180) / Math.PI + (rand() - 0.5) * 38,
          scale: 0.72 + rand() * 0.58 + (layer === 0 ? 0.15 : 0),
          layer,
          amberBud,
          swayDur: 4.8 + rand() * 2.6,
          swayDelay: rand() * 2.2,
        });
      }
    });

    leaves.sort((a, b) => a.layer - b.layer);

    const staggerStep = directions.length > 5 ? 0.14 : 0.2;
    const growDelaySec = 0.44 + idx * staggerStep;
    const bloomDelaySec = growDelaySec + 0.5;

    return {
      direction: dir,
      index: idx,
      boughWoodPath: buildTaperedWoodPath(boughCurve, spec.rStart, spec.rEnd),
      boughCenterPath: toCenterSvgPath(boughCurve),
      boughLength: curveLength(boughCurve),
      barkLines: buildBarkLines(boughCurve, spec.rStart, spec.rEnd, [-0.38, 0.25]),
      twigs,
      leaves,
      badgeX: spec.badgeX,
      badgeY: spec.badgeY,
      badgeAnchor: spec.badgeAnchor,
      growDelaySec,
      bloomDelaySec,
      hasMissingPdf,
      fullCount,
      repCount: repPapers.length,
    };
  });

  return {
    trunkWoodPath: buildTaperedWoodPath(trunkCurve, 24, 15, true),
    trunkCenterPath: toCenterSvgPath(trunkCurve),
    trunkLength: curveLength(trunkCurve),
    trunkBarkLines: buildBarkLines(trunkCurve, 24, 15, [-0.46, -0.14, 0.22, 0.5]),
    roots,
    branches,
  };
}
