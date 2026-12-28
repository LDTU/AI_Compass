/** Biểu tượng vẽ riêng, cùng nét tròn dày với Bơ. */
const PATHS = {
  mic: "M12 3a3.5 3.5 0 0 1 3.5 3.5v5a3.5 3.5 0 0 1-7 0v-5A3.5 3.5 0 0 1 12 3ZM5 11.5a7 7 0 0 0 14 0M12 18.5V22",
  keyboard: "M3.5 6h17A1.5 1.5 0 0 1 22 7.5v9a1.5 1.5 0 0 1-1.5 1.5h-17A1.5 1.5 0 0 1 2 16.5v-9A1.5 1.5 0 0 1 3.5 6ZM6 10h.01M10 10h.01M14 10h.01M18 10h.01M8 14h8",
  bar: "M3 7h18v10H3zM9 7v10M15 7v10M3 12h.01",
  notebook: "M6 3h12a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6zM6 3v18M3 7h3M3 12h3M3 17h3M10 8h6M10 12h6",
  sound: "M4 9.5v5h3.5L12 19V5L7.5 9.5zM15.5 9a4 4 0 0 1 0 6M18 6.5a8 8 0 0 1 0 11",
  mute: "M4 9.5v5h3.5L12 19V5L7.5 9.5zM16 10l5 4M21 10l-5 4",
  back: "M14.5 5 7.5 12l7 7",
  check: "M4.5 12.5 10 18 20 6.5",
  search: "M10.5 4a6.5 6.5 0 1 1 0 13 6.5 6.5 0 0 1 0-13ZM15.5 15.5 21 21",
  bulb: "M9 18h6M10 21.5h4M8.5 15A6.5 6.5 0 1 1 15.5 15c-.6.6-.8 1.6-.8 3H9.3c0-1.4-.2-2.4-.8-3Z",
  send: "M4 12 21 4l-6 17-3.5-7z",
  plus: "M12 5v14M5 12h14",
  minus: "M5 12h14",
  lock: "M6 11h12v10H6zM8.5 11V7.5a3.5 3.5 0 0 1 7 0V11",
  redo: "M5 5v5h5M5.500 10A7.500 7.500 0 1 1 5 14.500",
  key: "M8 8a4 4 0 1 1 0 8 4 4 0 0 1 0-8ZM12 12h9.500M17.500 12v3.500M21 12v2.500",
  tiles: "M3.500 4.500h7v6h-7zM13.500 4.500h7v6h-7zM3.500 13.500h17v6h-17z",
  report: "M6 3h9l4 4v14H6zM14.500 3v4.500H19M9.500 12h6M9.500 16h4",
  edit: "M4 20l1-4.500L16 4.500l3.500 3.500L8.500 19zM13.500 7l3.500 3.500",
  star: "M12 3.500l2.600 5.400 5.900.8-4.300 4.100 1 5.900-5.200-2.800-5.200 2.800 1-5.900L3.500 9.700l5.900-.8z",
  phone: "M6.500 3.500h3l1.500 4.500-2 1.500a11 11 0 0 0 5.500 5.500l1.500-2 4.500 1.500v3a2 2 0 0 1-2.200 2A17 17 0 0 1 4.500 5.700a2 2 0 0 1 2-2.200Z",
  hangup: "M3 14.500v-2C7.500 7.500 16.500 7.500 21 12.500v2l-4.500 1.500-1-3a10 10 0 0 0-7 0l-1 3z",
} as const;
export type IconName = keyof typeof PATHS;

export function Icon({ name, className = "size-6" }: { name: IconName; className?: string }) {
  return (
    <svg viewBox="0 0 24 24" aria-hidden className={`shrink-0 ${className}`} fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round">
      <path d={PATHS[name]} pathLength={1} />
    </svg>
  );
}
