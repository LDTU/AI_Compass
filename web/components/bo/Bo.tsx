import { shared } from "@/copy/shared";

/** Bơ: nửa quả bơ, hạt là cái bụng, bút chì cài đầu. Vẽ gốc bằng SVG, 9 biểu cảm (§14.7.1). */
export const MOODS = ["idle", "listening", "thinking", "talking", "confused", "happy", "proud", "detective", "sleepy"] as const;
export type Mood = (typeof MOODS)[number];

type Eyes = "open" | "up" | "side" | "arc" | "half" | "smug";
type Mouth = "smile" | "small" | "wave" | "grin" | "smirk" | "flat";
type Look = { eyes: Eyes; mouth: Mouth; brows?: [number, number, number, number]; left: string; right: string; tilt?: number };

// Tay: nét cong từ vai tới bàn tay (điểm cuối là bàn tay)
const DOWN_L = "M33 168 Q8 180 11 206";
const DOWN_R = "M207 168 Q232 180 229 206";
const LOOKS: Record<Mood, Look> = {
  idle: { eyes: "open", mouth: "smile", left: DOWN_L, right: DOWN_R },
  listening: { eyes: "open", mouth: "small", brows: [90, -2, 90, 2], left: DOWN_L, right: "M206 168 Q236 146 196 104", tilt: 5 },
  thinking: { eyes: "up", mouth: "flat", brows: [90, -3, 86, 3], left: DOWN_L, right: "M207 184 Q214 156 158 154" },
  talking: { eyes: "open", mouth: "smile", left: "M33 170 Q6 166 8 138", right: DOWN_R },
  confused: { eyes: "side", mouth: "wave", brows: [92, -4, 84, 4], left: DOWN_L, right: "M206 170 Q238 146 200 88", tilt: -5 },
  happy: { eyes: "arc", mouth: "grin", left: "M36 166 Q4 142 12 106", right: "M204 166 Q236 142 228 106" },
  proud: { eyes: "smug", mouth: "smirk", brows: [89, 3, 79, -2], left: "M31 170 Q-6 196 38 218", right: "M209 170 Q246 196 202 218", tilt: -3 },
  detective: { eyes: "open", mouth: "small", brows: [89, 1, 82, 0], left: DOWN_L, right: "M207 182 Q234 172 210 150" },
  sleepy: { eyes: "half", mouth: "flat", left: DOWN_L, right: DOWN_R, tilt: 4 },
};

const stroke = { stroke: "var(--color-bo-800)", strokeWidth: 5, strokeLinecap: "round", strokeLinejoin: "round" } as const;
const ink = { stroke: "var(--color-ink)", strokeWidth: 4.5, strokeLinecap: "round", strokeLinejoin: "round", fill: "none" } as const;

/** Một món đồ, hình ở public/bo.svg: đặt ngoài JS vì /learn đã sát trần. Lớp nào không có thì không vẽ gì. */
export const Wear = ({ code, back }: { code: string; back?: boolean }) => <use href={`/bo.svg#${code}${back ? "-sau" : ""}`} />;

export function Bo({ mood = "idle", talk = 0, still = false, wears = [], className }: { mood?: Mood; talk?: number; still?: boolean; wears?: string[]; className?: string }) {
  const look = LOOKS[mood];
  const inFront = mood === "thinking" || mood === "proud"; // tay chống cằm, chống hông
  return (
    <svg viewBox="0 0 240 292" role="img" aria-label={shared.mood[mood]} className={still ? className : `bo-live ${className ?? ""}`} data-mood={mood}>
      <ellipse className="bo-shadow" cx="120" cy="280" rx="66" ry="8" fill="var(--color-ink)" opacity=".1" />
      {/* Chuyển động theo biểu cảm nằm ở design/motion.css. `key`: đổi biểu cảm thì nhịp thở và chớp mắt bắt đầu lại */}
      <g key={mood} className="bo-body">
        <path d="M96 262v14M144 262v14" {...stroke} strokeWidth={13} />
        <path d="M96 262v13M144 262v13" stroke="var(--color-bo-500)" strokeWidth={6} strokeLinecap="round" />
        <g transform={`rotate(${look.tilt ?? 0} 120 250)`}>
          {wears.map((w) => <Wear key={w} code={w} back />)}
          {!inFront && <Arm d={look.left} side="l" />}
          {!inFront && <Arm d={look.right} side="r" />}
          {/* vỏ và thịt quả */}
          <path d="M120 12c28 0 44 27 54 64 11 41 42 62 42 110 0 50-42 80-96 80s-96-30-96-80c0-48 31-69 42-110 10-37 26-64 54-64Z" fill="var(--color-bo-500)" {...stroke} />
          <path d="M120 27c20 0 32 22 41 55 12 44 40 62 40 104 0 41-35 66-81 66s-81-25-81-66c0-42 28-60 40-104 9-33 21-55 41-55Z" fill="var(--color-bo-flesh)" />
          {!wears.some((w) => w.startsWith("mu")) && <Pencil />}
          <Seed mood={mood} still={still} />
          <ellipse cx="78" cy="131" rx="8" ry="5" fill="var(--color-seed-300)" opacity=".5" />
          <ellipse cx="162" cy="131" rx="8" ry="5" fill="var(--color-seed-300)" opacity=".5" />
          <Brows at={look.brows} />
          <EyePair kind={look.eyes} blink={!still && look.eyes === "open" && mood !== "detective"} />
          <MouthShape kind={look.mouth} talk={talk} />
          {wears.map((w) => <Wear key={w} code={w} />)}
          {inFront && <Arm d={look.left} side="l" />}
          {inFront && <Arm d={look.right} side="r" />}
          {mood === "detective" && <Magnifier />}
        </g>
      </g>
      {mood === "sleepy" && (
        <g className="bo-fx" fill="none" stroke="var(--color-ink-soft)" strokeWidth="4" strokeLinecap="round" strokeLinejoin="round">
          <path d="M184 52h16l-16 18h16M208 22h12l-12 14h12" />
        </g>
      )}
      {mood === "confused" && (
        <g className="bo-fx" fill="none" stroke="var(--color-seed-600)" strokeWidth="6" strokeLinecap="round">
          <path d="M194 38c0-18 26-16 24 0-1 10-12 10-12 22" />
          <path d="M206 74v.5" strokeWidth="8" />
        </g>
      )}
      {mood === "thinking" && (
        <g className="bo-fx" fill="var(--color-ink-soft)">
          <circle cx="182" cy="62" r="4" />
          <circle cx="198" cy="44" r="6" />
          <circle cx="220" cy="22" r="9" />
        </g>
      )}
      {mood === "happy" && (
        <g className="bo-fx" stroke="var(--color-seed-600)" strokeWidth="5" strokeLinecap="round">
          <path d="M42 58l-10-10M58 38l-4-14M198 58l10-10M182 38l4-14" />
        </g>
      )}
    </svg>
  );
}

function Arm({ d, side }: { d: string; side: "l" | "r" }) {
  const [x, y] = d.split(" ").slice(-2);
  return (
    <g className={`bo-arm-${side}`}>
      <path d={d} fill="none" {...stroke} strokeWidth={14} />
      <path d={d} fill="none" stroke="var(--color-bo-500)" strokeWidth={6} strokeLinecap="round" />
      <circle cx={x} cy={y} r="8" fill="var(--color-bo-500)" {...stroke} strokeWidth={4} />
    </g>
  );
}

function Pencil() {
  return (
    <g transform="rotate(28 158 44)" stroke="var(--color-seed-800)" strokeWidth="3" strokeLinejoin="round">
      <rect x="152" y="16" width="12" height="46" fill="var(--color-fuzzy-bg)" />
      <rect x="152" y="8" width="12" height="9" rx="3" fill="var(--color-detective-600)" />
      <path d="M152 62h12l-6 14Z" fill="var(--color-paper)" />
    </g>
  );
}

function Seed({ mood, still }: { mood: Mood; still: boolean }) {
  return (
    <g className={mood === "thinking" && !still ? "animate-spin-slow" : undefined} style={{ transformOrigin: "120px 204px", animationDuration: "5s" }}>
      <ellipse cx="120" cy="204" rx="39" ry="38" fill="var(--color-seed-600)" stroke="var(--color-seed-800)" strokeWidth="5" />
      <path d="M97 196c3-11 11-17 21-18" fill="none" stroke="var(--color-seed-300)" strokeWidth="7" strokeLinecap="round" />
    </g>
  );
}

function Brows({ at }: { at: Look["brows"] }) {
  if (!at) return null;
  const [ly, ls, ry, rs] = at;
  return <path d={`M84 ${ly - ls}L106 ${ly + ls}M134 ${ry - rs}L156 ${ry + rs}`} {...ink} />;
}

function EyePair({ kind, blink }: { kind: Eyes; blink: boolean }) {
  if (kind === "arc") return <path d="M82 116q13-16 26 0M132 116q13-16 26 0" {...ink} strokeWidth={5.5} />;
  const [dx, dy] = ({ open: [0, 0], up: [3, -5], side: [5, -2], half: [0, 2], smug: [0, 1] } as const)[kind];
  return (
    <g className={blink ? "animate-blink" : undefined} style={{ transformOrigin: "120px 113px" }}>
      {[95, 145].map((x) => (
        <g key={x}>
          <ellipse cx={x} cy="112" rx="13" ry="14.5" fill="var(--color-white)" stroke="var(--color-ink)" strokeWidth="3.5" />
          <circle cx={x + dx} cy={113 + dy} r="7.5" fill="var(--color-ink)" />
          <circle cx={x + dx + 2.6} cy={110 + dy} r="2.5" fill="var(--color-white)" />
          {(kind === "half" || kind === "smug") && (
            <path d={`M${x - 15} ${kind === "half" ? 113 : 107}a15 16 0 0 1 30 0Z`} fill="var(--color-bo-flesh)" stroke="var(--color-ink)" strokeWidth="3.5" strokeLinejoin="round" />
          )}
        </g>
      ))}
    </g>
  );
}

function MouthShape({ kind, talk }: { kind: Mouth; talk: number }) {
  if (talk > 0.12) {
    const open = 3 + Math.min(1, talk) * 10;
    return (
      <g>
        <ellipse cx="120" cy={141 + open / 3} rx="11" ry={open} fill="var(--color-seed-800)" stroke="var(--color-ink)" strokeWidth="4" />
      </g>
    );
  }
  if (kind === "grin") return <path d="M102 135q18 4 36 0-3 20-18 20t-18-20Z" fill="var(--color-seed-800)" stroke="var(--color-ink)" strokeWidth="4.5" strokeLinejoin="round" />;
  const d = { smile: "M106 139q14 13 28 0", small: "M113 142q7 6 14 0", wave: "M104 144q8-8 16 0t16 0", smirk: "M106 143q18 8 30-6", flat: "M111 144h18" }[kind];
  return <path d={d} {...ink} />;
}

function Magnifier() {
  return (
    <g className="bo-lens">
      <path d="M210 152 186 134" stroke="var(--color-seed-800)" strokeWidth="11" strokeLinecap="round" />
      <circle cx="166" cy="116" r="27" fill="var(--color-detective-50)" fillOpacity=".72" stroke="var(--color-detective-600)" strokeWidth="7" />
      <ellipse cx="160" cy="116" rx="16" ry="18" fill="var(--color-white)" stroke="var(--color-ink)" strokeWidth="3.5" />
      <circle cx="160" cy="117" r="10" fill="var(--color-ink)" />
      <circle cx="164" cy="112" r="3.4" fill="var(--color-white)" />
    </g>
  );
}
