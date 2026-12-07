import type { ReactNode } from "react";

/**
 * The previous icon set was painted with CSS masks over stroke-only SVGs: at
 * 15–19px the 1.8px stroke lands under a pixel and the shape greys out. These
 * are real inline SVGs drawn at 24 units with a 2px stroke, so every glyph
 * stays a solid, distinguishable silhouette at any size, and `currentColor`
 * lets each surface tint it.
 */
const STROKE = {
  fill: "none",
  stroke: "currentColor",
  strokeWidth: 2,
  strokeLinecap: "round",
  strokeLinejoin: "round",
} as const;

const ICONS: Record<string, ReactNode> = {
  radar: (
    <>
      <circle cx="12" cy="12" r="8.5" />
      <path d="M12 12 18 6.4" />
      <circle cx="15.6" cy="9" r="1.4" fill="currentColor" stroke="none" />
    </>
  ),
  spark: (
    <>
      <path d="M12 3.6 13.9 9.2 19.5 11.1 13.9 13 12 18.6 10.1 13 4.5 11.1 10.1 9.2Z" />
      <path d="M18.4 16.6l.7 2 2 .7-2 .7-.7 2-.7-2-2-.7 2-.7Z" />
    </>
  ),
  grid: (
    <>
      <rect x="3.6" y="3.6" width="7" height="7" rx="2.2" />
      <rect x="13.4" y="3.6" width="7" height="7" rx="2.2" />
      <rect x="3.6" y="13.4" width="7" height="7" rx="2.2" />
      <rect x="13.4" y="13.4" width="7" height="7" rx="2.2" />
    </>
  ),
  pen: (
    <>
      <path d="M4 20h3.6L19 8.6a2.4 2.4 0 0 0-3.4-3.4L4.2 16.6Z" />
      <path d="M14.4 6.6 17.8 10" />
    </>
  ),
  sliders: (
    <>
      <path d="M4 7h9M17 7h3M4 17h3M11 17h9" />
      <circle cx="15" cy="7" r="2.4" />
      <circle cx="9" cy="17" r="2.4" />
    </>
  ),
  sun: (
    <>
      <circle cx="12" cy="12" r="4.2" />
      <path d="M12 2.6v2.2M12 19.2v2.2M2.6 12h2.2M19.2 12h2.2M5.4 5.4l1.6 1.6M17 17l1.6 1.6M18.6 5.4 17 7M7 17l-1.6 1.6" />
    </>
  ),
  close: <path d="M6 6l12 12M18 6 6 18" />,
  copy: (
    <>
      <rect x="8.6" y="8.6" width="11.8" height="11.8" rx="3" />
      <path d="M15.4 5.6a2 2 0 0 0-2-2H6.2a2.6 2.6 0 0 0-2.6 2.6v7.2a2 2 0 0 0 2 2" />
    </>
  ),
  external: (
    <>
      <path d="M13.4 4h6.6v6.6M20 4l-8.4 8.4" />
      <path d="M18 14v4.6a2.4 2.4 0 0 1-2.4 2.4H5.4A2.4 2.4 0 0 1 3 18.6V8.4A2.4 2.4 0 0 1 5.4 6h4.8" />
    </>
  ),
  refresh: (
    <>
      <path d="M20 12a8 8 0 1 1-2.6-5.9" />
      <path d="M20.4 4v4.6h-4.6" />
    </>
  ),
  feed_x: (
    <path
      d="M4.4 4h4.1l3.9 5.2L16.6 4H20l-6 7.9 6.2 8.1h-4.1l-4.3-5.6-4.5 5.6H4l6.5-8.2Z"
      fill="currentColor"
      stroke="none"
    />
  ),
  feed_linkedin: (
    <>
      <rect x="3.4" y="3.4" width="17.2" height="17.2" rx="4.6" />
      <circle cx="8.1" cy="9" r="1.35" fill="currentColor" stroke="none" />
      <path d="M8.1 11.6V16.4M12.6 16.4v-4.8M12.6 13.4c0-1.1 1-1.8 2.1-1.8s2 .7 2 2v2.8" />
    </>
  ),
  feed_instagram: (
    <>
      <rect x="3.5" y="3.5" width="17" height="17" rx="5" />
      <circle cx="12" cy="12" r="4.1" />
      <circle cx="17.1" cy="6.9" r="1.25" fill="currentColor" stroke="none" />
    </>
  ),
  feed_telegram: (
    <>
      <path d="M20.4 4.2 3.4 10.5a.6.6 0 0 0 0 1.1l4.6 1.5 1.8 5.4a.6.6 0 0 0 1 .2l2.6-2.5 4.3 3a.6.6 0 0 0 .9-.4l3-13.2a.6.6 0 0 0-.8-.6Z" />
      <path d="M8 13.1 20.4 4.2" />
    </>
  ),
  feed_youtube: (
    <>
      <rect x="2.6" y="5.4" width="18.8" height="13.2" rx="4.2" />
      <path d="M10.2 9.6 15.4 12l-5.2 2.4Z" fill="currentColor" />
    </>
  ),
  feed_reddit: (
    <>
      <circle cx="12" cy="13.6" r="6.4" />
      <path d="M12 7.2V4.6M12 4.6c1.9 0 3.2 1.4 3.2 3" />
      <circle cx="9.4" cy="12.6" r="1.05" fill="currentColor" stroke="none" />
      <circle cx="14.6" cy="12.6" r="1.05" fill="currentColor" stroke="none" />
      <path d="M9.6 16.2c1.4 1 3.4 1 4.8 0" />
    </>
  ),
  feed_hackernews: (
    <>
      <rect x="3.4" y="3.4" width="17.2" height="17.2" rx="3.6" />
      <path d="M8.6 8.2 12 12.9l3.4-4.7" />
      <path d="M12 12.9v3.1" />
    </>
  ),
  feed_github: (
    <>
      <circle cx="7" cy="6.2" r="2.4" />
      <circle cx="7" cy="17.8" r="2.4" />
      <circle cx="17" cy="9.4" r="2.4" />
      <path d="M7 8.6v6.8" />
      <path d="M17 11.8c0 2.6-2 3.6-5 4.2" />
    </>
  ),
  feed_rss: (
    <>
      <circle cx="6.2" cy="17.8" r="1.7" fill="currentColor" stroke="none" />
      <path d="M4.6 11.4a8 8 0 0 1 8 8" />
      <path d="M4.6 5.4a14 14 0 0 1 14 14" />
    </>
  ),
  feed_google_news: (
    <>
      <path d="M4 5.4h11.4a2.2 2.2 0 0 1 2.2 2.2v11H6.2A2.2 2.2 0 0 1 4 16.4Z" />
      <path d="M17.6 8.6H20v8a2.2 2.2 0 0 1-2.2 2.2" />
      <path d="M7.2 9.2h6.4M7.2 12.2h6.4M7.2 15.2h3.8" />
    </>
  ),
  feed_google_trends: (
    <>
      <path d="M3.4 17.4 9 11.4l4 4 7.6-8" />
      <path d="M15.8 7.2h4.8v4.8" />
    </>
  ),
};

export function IconBody({ name }: { name: string }): ReactNode {
  return ICONS[name.replace(/\.svg$/, "")] ?? ICONS.radar;
}

export const ICON_STROKE = STROKE;
