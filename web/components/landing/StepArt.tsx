import type { ReactNode } from "react";

/** Hình của năm bước, vẽ cùng nét với Bơ. Hình đứng yên đã đủ nghĩa; phần chuyển động ở design/motion.css. */
const line = { fill: "none", stroke: "var(--color-ink)", strokeWidth: 3.5, strokeLinecap: "round", strokeLinejoin: "round" } as const;
const soft = { ...line, stroke: "var(--color-line-strong)", strokeWidth: 3 } as const;

const Frame = ({ children }: { children: ReactNode }) => (
  <svg viewBox="0 0 96 96" aria-hidden data-art className="w-full max-w-28 overflow-visible">
    <circle cx="48" cy="50" r="42" fill="var(--color-bo-100)" />
    {children}
  </svg>
);

/** Khởi động: Bơ mở lời bằng một câu hỏi, chữ hiện dần rồi con đáp lại */
const Ask = () => (
  <Frame>
    <path d="M20 16h44a8 8 0 0 1 8 8v20a8 8 0 0 1-8 8H38L26 63V52h-6a8 8 0 0 1-8-8V24a8 8 0 0 1 8-8Z" fill="var(--color-white)" stroke="var(--color-bo-600)" strokeWidth="4" strokeLinejoin="round" />
    <path className="art-draw" pathLength={1} d="M35 29c0-9 14-9 14-1 0 5-7 5-7 10M42 44v.500" {...line} strokeWidth={4.5} />
    <g className="art-slide">
      <path d="M46 60h32a7 7 0 0 1 7 7v9a7 7 0 0 1-7 7H46a7 7 0 0 1-7-7v-9a7 7 0 0 1 7-7Z" fill="var(--color-fuzzy-bg)" stroke="var(--color-ink)" strokeWidth="3.500" />
      <path d="M50 71.500h24" {...line} />
    </g>
  </Frame>
);

/** Dạy Bơ: thẻ chữ rơi vào hạt, tức là vào trí nhớ của Bơ */
const Teach = () => (
  <Frame>
    <path d="M46 16c12 0 17 11 21 25 4 13 14 19 14 31 0 14-15 20-35 20s-35-6-35-20c0-12 10-18 14-31 4-14 9-25 21-25Z" fill="var(--color-bo-flesh)" stroke="var(--color-bo-600)" strokeWidth="6" />
    <circle cx="46" cy="65" r="19" fill="var(--color-seed-600)" stroke="var(--color-seed-800)" strokeWidth="3" />
    <g className="art-drop">
      <rect x="33" y="24" width="38" height="26" rx="5" fill="var(--color-white)" stroke="var(--color-ink)" strokeWidth="3.500" transform="rotate(8 52 37)" />
      <path d="M42 32.500l20 3M41 40.500l13 2" {...soft} />
    </g>
  </Frame>
);

/** Bắt lỗi: kính lúp dò các dòng, bút tím khoanh dòng chưa ổn */
const Catch = () => (
  <Frame>
    <rect x="18" y="16" width="56" height="68" rx="7" fill="var(--color-white)" stroke="var(--color-ink)" strokeWidth="3.500" />
    <path d="M28 32h34M30 50h28M28 68h26" {...soft} />
    <path className="art-draw-2" pathLength={1} d="M60 41c-14-5-36-3-37 8s26 13 38 8 11-15-6-18" {...line} stroke="var(--color-detective-600)" />
    <g className="art-look">
      <circle cx="70" cy="64" r="13" fill="var(--color-detective-50)" fillOpacity=".8" stroke="var(--color-detective-600)" strokeWidth="5" />
      <path d="M79 74l9 10" {...line} strokeWidth={7} />
    </g>
  </Frame>
);

/** Bơ đi thi: tờ bài được chấm từng câu */
const Exam = () => (
  <Frame>
    <rect x="20" y="14" width="56" height="72" rx="7" fill="var(--color-white)" stroke="var(--color-ink)" strokeWidth="3.500" />
    <path d="M44 36h22M44 62h22" {...soft} />
    <path className="art-draw" pathLength={1} d="M28 36l5 5 8-11" {...line} stroke="var(--color-bo-600)" strokeWidth={4.5} />
    <path className="art-draw-2" pathLength={1} d="M28 62l5 5 8-11" {...line} stroke="var(--color-bo-600)" strokeWidth={4.5} />
  </Frame>
);

/** Tổng kết: thanh đầy dần, ngôi sao đóng xuống */
const Finish = () => (
  <Frame>
    <path className="art-star" d="M48 8l5.700 11.700 12.800 1.800-9.300 9 2.200 12.700L48 37.200l-11.400 6 2.200-12.700-9.300-9 12.800-1.800Z" fill="var(--color-fuzzy-bg)" stroke="var(--color-seed-600)" strokeWidth="3.500" strokeLinejoin="round" />
    <rect x="14" y="56" width="68" height="22" rx="6" fill="var(--color-white)" stroke="var(--color-ink)" strokeWidth="3.500" />
    <g className="art-fill" fill="var(--color-seed-600)">
      <rect x="17" y="59" width="19.500" height="16" />
      <rect x="38.250" y="59" width="19.500" height="16" />
      <rect x="59.500" y="59" width="19.500" height="16" />
    </g>
  </Frame>
);

export const STEP_ART = [Ask, Teach, Catch, Exam, Finish];
