import type { Topic } from "./types";

/**
 * Subject categories for the feed. They are derived from the topic label and
 * keywords, not stored in the digest: one rule table keeps the filters honest
 * and lets a new digest fall into place without another engine field.
 */
export interface CategoryMeta {
  fa: string;
  en: string;
  icon: string;
  hue: string;
}

export const CATEGORY: Record<string, CategoryMeta> = {
  ai: { fa: "هوش مصنوعی", en: "AI", icon: "spark.svg", hue: "--p-instagram" },
  product: { fa: "محصول و پلتفرم", en: "PRODUCT", icon: "radar.svg", hue: "--p-linkedin" },
  business: { fa: "کسب‌وکار و بازار", en: "BUSINESS", icon: "feed_google_trends.svg", hue: "--p-google_trends" },
  policy: { fa: "قانون و جامعه", en: "POLICY", icon: "feed_google_news.svg", hue: "--p-google_news" },
  dev: { fa: "توسعه و کد", en: "DEV", icon: "feed_github.svg", hue: "--p-github" },
  hardware: { fa: "سخت‌افزار", en: "HARDWARE", icon: "grid.svg", hue: "--p-rss" },
  science: { fa: "علم و فضا", en: "SCIENCE", icon: "grid.svg", hue: "--p-youtube" },
  sport: { fa: "ورزش و سرگرمی", en: "SPORT", icon: "radar.svg", hue: "--p-reddit" },
  other: { fa: "متفرقه", en: "OTHER", icon: "radar.svg", hue: "--p-x" },
};

const RULES: [string, RegExp][] = [
  [
    "sport",
    /\b(spurs|arsenal|football|soccer|match|league|nba|fifa|olympic|tennis|f1)\b|فوتبال|ورزش|لیگ|بازی/iu,
  ],
  [
    "ai",
    /\b(ai|a\.i\.|llm|agent|agentic|model|inference|gpu|prompt|rag|transformer|openai|anthropic|chatbot|chatgpt|gemini|claude|deepseek|machine learning|neural|diffusion)\b|هوش مصنوعی|مدل زبانی|چت‌بات/iu,
  ],
  [
    "hardware",
    /\b(rtx|gtx|gpu|cpu|chip|nvidia|amd|intel|arm|tsmc|ram|ssd|silicon|wafer)\b|سخت‌افزار|پردازنده|کارت گرافیک/iu,
  ],
  [
    "science",
    /\b(spacex|satellite|orbit|nasa|rocket|space|physics|quantum|biology|paper|research|study)\b|فضا|ماهواره|علمی|پژوهش/iu,
  ],
  [
    "policy",
    /\b(regulation|regulate|law|lawsuit|court|ban|policy|protest|government|senate|congress|california|eu|privacy|antitrust)\b|قانون|دولت|تنظیم‌گری|اعتراض|حریم خصوصی|دادگاه/iu,
  ],
  [
    "business",
    /\b(market|price|pricing|revenue|funding|investor|ipo|stock|acquisition|startup|layoff|economy|inflation|sales|boom)\b|بازار|قیمت|سرمایه|استارتاپ|فروش|اقتصاد/iu,
  ],
  [
    "product",
    /\b(app|platform|launch|feature|update|release|etsy|amazon|apple|google|meta|microsoft|shopify|product|service|subscription)\b|محصول|اپلیکیشن|پلتفرم|نسخه|به‌روزرسانی/iu,
  ],
  [
    "dev",
    /\b(github|nodejs|node\.js|react|typescript|javascript|python|api|sdk|open source|open-source|devops|docker|kubernetes|compiler|database|sql)\b|توسعه|برنامه‌نویسی|کد باز|ریپازیتوری/iu,
  ],
];

export function categoryOf(topic: Topic | null | undefined): string {
  if (!topic) return "other";
  const haystack = [topic.label, topic.fa, ...(topic.keywords ?? [])].filter(Boolean).join(" ");
  for (const [key, rule] of RULES) {
    if (rule.test(haystack)) return key;
  }
  return "other";
}

export function categoryMeta(key: string): CategoryMeta {
  return CATEGORY[key] ?? { fa: "متفرقه", en: "OTHER", icon: "radar.svg", hue: "--p-x" };
}
