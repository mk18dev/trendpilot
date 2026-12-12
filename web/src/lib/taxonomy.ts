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

/**
 * Every category counts its own hits and the strongest one wins. The table used
 * to stop at the first match, so one broad word ("ai") took every story that
 * merely mentioned a model: on the 2026-12-12 digest five of eight topics fell
 * into "other" and the category filter offered almost nothing. Counting makes
 * "AI is about to bestow income inequality" business (income and inequality
 * beat AI) and "Global Passport, Visa and Immigration Systems" policy, while a
 * plain model story still goes to AI.
 *
 * Order is the tie-break: the more specific subject wins when the counts are
 * equal, so "TRACE Act" (policy + AI) reads as policy.
 */
const ORDER = ["sport", "policy", "business", "ai", "hardware", "science", "product", "dev"] as const;

type RuleKey = (typeof ORDER)[number];

const RULES: Record<RuleKey, RegExp> = {
  sport: /\b(spurs|arsenal|football|soccer|nba|fifa|olympic|tennis|formula 1|f1|league|playoff|world cup)\b|فوتبال|ورزش|لیگ|قهرمانی|مسابقه/giu,
  policy:
    /\b(laws?|bill|act|legislation|regulat\w*|senate|congress|parliament|court|lawsuit|antitrust|privacy|immigration|visa|passport|deport|government|department|agency|policy|ban|protest|sanction|cdc|measles|outbreak|vaccin\w*|epidemi\w*|public health)\b|قانون|دولت|تنظیم‌گری|اعتراض|حریم خصوصی|دادگاه|وزارت|مهاجرت|سلامت عمومی/giu,
  business:
    /\b(market\w*|pric\w+|revenue|funding|investor\w*|ipo|stock|acquisition|startup\w*|layoff\w*|economy|inflation|income|inequality|wage\w*|jobs?|sales?|profit\w*|valuation)\b|بازار|قیمت|سرمایه|استارتاپ|فروش|اقتصاد|درآمد|اشتغال/giu,
  ai: /\b(ai|a\.i\.|llms?|agents?|agentic|models?|inference|prompt\w*|rag|transformer|openai|anthropic|chatbot|chatgpt|gemini|claude|deepseek|machine learning|neural|diffusion|generative|image generation|algorithm\w*)\b|هوش مصنوعی|مدل زبانی|چت‌بات|الگوریتم/giu,
  hardware:
    /\b(rtx|gtx|gpu\w*|cpu\w*|chip\w*|nvidia|amd|intel|tsmc|arm|silicon|wafer\w*|ssd|ram)\b|سخت‌افزار|پردازنده|کارت گرافیک/giu,
  science:
    /\b(spacex|satellite|orbit|nasa|rocket|space|physics|quantum|biolog\w*|research\w*|stud(y|ies)|paper\w*|climate|fusion|telescope)\b|فضا|ماهواره|علمی|پژوهش/giu,
  product:
    /\b(apps?|platform|launch|feature|update\w*|release\w*|etsy|amazon|apple|google|meta|microsoft|shopify|product\w*|service\w*|subscription|browser|android|ios|windows)\b|محصول|اپلیکیشن|پلتفرم|نسخه|به‌روزرسانی/giu,
  dev: /\b(github|nodejs|node\.js|react|typescript|javascript|python|api|sdk|open source|open-source|devops|docker|kubernetes|compiler|database|sql|repo\w*|codebase)\b|توسعه|برنامه‌نویسی|کد باز|ریپازیتوری/giu,
};

/** How many times each category's vocabulary appears in a topic. */
export function categoryScores(topic: Topic | null | undefined): Record<RuleKey, number> {
  const haystack = topic
    ? [topic.label, topic.fa, ...(topic.keywords ?? [])].filter(Boolean).join(" ")
    : "";
  const scores = {} as Record<RuleKey, number>;
  for (const key of ORDER) {
    scores[key] = haystack ? (haystack.match(RULES[key]) ?? []).length : 0;
  }
  return scores;
}

export function categoryOf(topic: Topic | null | undefined): string {
  if (!topic) return "other";
  const scores = categoryScores(topic);
  let best = "other";
  let bestScore = 0;
  for (const key of ORDER) {
    if (scores[key] > bestScore) {
      best = key;
      bestScore = scores[key];
    }
  }
  return best;
}

export function categoryMeta(key: string): CategoryMeta {
  return CATEGORY[key] ?? { fa: "متفرقه", en: "OTHER", icon: "radar.svg", hue: "--p-x" };
}
