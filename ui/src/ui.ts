// Shared Tailwind class strings, so buttons look the same everywhere.
const base =
  "cursor-pointer border px-3.5 py-1.5 font-medium transition disabled:cursor-default disabled:opacity-45";
export const btn = `${base} border-line bg-card text-ink hover:enabled:bg-soft`;
export const btnOk = `${base} border-ok bg-ok text-white hover:enabled:brightness-110`;
export const btnNo = `${base} border-bad/45 bg-card text-bad hover:enabled:bg-soft`;

/** Type pill; needs an ancestor (or itself) with data-type so --tc is defined. */
export const pill =
  "whitespace-nowrap px-2.5 py-px text-[11px] font-bold text-(--tc) bg-[color-mix(in_srgb,var(--tc)_13%,transparent)]";
