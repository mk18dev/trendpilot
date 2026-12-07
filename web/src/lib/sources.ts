export interface SourceMeta {
  fa: string;
  en: string;
  icon: string;
  group: string;
  hue: string;
}

export const SOURCES: Record<string, SourceMeta> = {
  x: { fa: "ایکس", en: "X", icon: "feed_x.svg", group: "شبکه‌ها", hue: "--p-x" },
  linkedin: {
    fa: "لینکدین",
    en: "LinkedIn",
    icon: "feed_linkedin.svg",
    group: "شبکه‌ها",
    hue: "--p-linkedin",
  },
  instagram: {
    fa: "اینستاگرام",
    en: "Instagram",
    icon: "feed_instagram.svg",
    group: "شبکه‌ها",
    hue: "--p-instagram",
  },
  telegram: {
    fa: "تلگرام",
    en: "Telegram",
    icon: "feed_telegram.svg",
    group: "شبکه‌ها",
    hue: "--p-telegram",
  },
  youtube: {
    fa: "یوتیوب",
    en: "YouTube",
    icon: "feed_youtube.svg",
    group: "شبکه‌ها",
    hue: "--p-youtube",
  },
  reddit: { fa: "ردیت", en: "Reddit", icon: "feed_reddit.svg", group: "انجمن‌ها", hue: "--p-reddit" },
  hackernews: {
    fa: "هکریوز",
    en: "Hacker News",
    icon: "feed_hackernews.svg",
    group: "انجمن‌ها",
    hue: "--p-hackernews",
  },
  github: {
    fa: "گیت‌هاب",
    en: "GitHub",
    icon: "feed_github.svg",
    group: "فنی",
    hue: "--p-github",
  },
  rss: { fa: "آر‌اس‌اس", en: "RSS", icon: "feed_rss.svg", group: "فنی", hue: "--p-rss" },
  google_news: {
    fa: "گوگل‌نیوز",
    en: "Google News",
    icon: "feed_google_news.svg",
    group: "خبری",
    hue: "--p-google_news",
  },
  google_trends: {
    fa: "ترندز",
    en: "Trends",
    icon: "feed_google_trends.svg",
    group: "خبری",
    hue: "--p-google_trends",
  },
};

export const FORMAT: Record<string, string> = {
  thread: "رشته",
  contrarian: "خلاف جریان",
  teardown: "تشریح",
  checklist: "چک‌لیست",
  prediction: "پیش‌بینی",
  story: "داستان",
  list: "فهرست",
  casestudy: "مطالعه موردی",
  myth: "باور رایج",
  carousel: "کاروسل",
  reel: "ریل",
  quote: "نقل‌قول",
  analysis: "تحلیل",
  roundup: "جمع‌بندی",
  post: "پست",
};

export const STANCE: Record<string, string> = {
  analytical: "تحلیلی",
  practical: "عملی",
  personal: "روایی",
};

export const STATUS: Record<string, [string, string]> = {
  healthy: ["سالم", "ok"],
  degraded: ["کند", "warn"],
  empty: ["اجرای قدیمی", "warn"],
  blocked: ["مسدود", "warn"],
  unknown: ["نامشخص", ""],
  disabled: ["خاموش", ""],
};

export const ALIAS: Record<string, string> = {
  x: "x_public",
  linkedin: "linkedin_public",
  instagram: "instagram_public",
};

export const STATUS_ORDER = ["healthy", "degraded", "empty", "blocked", "unknown", "disabled"];

export const GROUPS: { name: string; en: string }[] = [
  { name: "شبکه‌ها", en: "SOCIAL" },
  { name: "انجمن‌ها", en: "FORUMS" },
  { name: "فنی", en: "DEV" },
  { name: "خبری", en: "NEWS" },
];

export const SOURCE_KEYS = Object.keys(SOURCES);
