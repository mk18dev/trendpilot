import { fa } from "./format";

export const PLATFORM_LABEL: Record<string, string> = {
  x: "X (توییتر)",
  linkedin: "LinkedIn",
  instagram: "Instagram",
  telegram: "Telegram",
};

export const TONE_LABEL: Record<string, string> = {
  analytic: "تحلیلی و مستند",
  story: "روایی و شخصی",
  check: "عملی و چک‌لیستی",
  ask: "پرسشی و گفت‌وگوطلب",
};

export const LENGTH_LABEL: Record<string, string> = {
  short: "کوتاه",
  mid: "متوسط",
  long: "بلند",
};

export const PLATFORM_RULES: Record<string, string> = {
  x: "یک توییت مستقل یا رشته‌ی کوتاه. هر توییت حداکثر ۲۸۰ نویسه. توییت اول باید به‌تنهایی ارزش خواندن داشته باشد؛ بین توییت‌ها خط «——» بگذار.",
  linkedin:
    "خط اول قلاب، بعد یک خط خالی، بعد پاراگراف‌های دو-سه خطی. دو یا سه نکته‌ی عملی بدون بولت‌های تزئینی. هشتگ فقط اگر واقعاً به دیده‌شدن کمک می‌کند، حداکثر سه‌تا.",
  instagram:
    "کاروسل شماره‌دار: هر اسلاید با «۱ —» شروع شود، حداکثر ۶ اسلاید، اسلاید آخر دعوت به ذخیره یا پاسخ.",
  telegram:
    "پست کانالی با خطوط کوتاه. حداکثر یک ایموجی در ابتدای هر بخش، منبع را در انتها بیاور، بدون تیترهای مارک‌داون.",
};

export const COMPOSE_SYSTEM =
  "تو بهترین کاپی‌رایتر فارسی‌زبان در حوزه‌ی فناوری و کسب‌وکار هستی. فقط JSON برمی‌گردانی، بدون مقدمه و بدون بلوک کد.";

export interface ComposeBody {
  hook?: string;
  angle?: string;
  why?: string;
  quote?: string;
  author?: string;
  source?: string;
  url?: string;
  platform?: string;
  tone?: string;
  length?: string;
  seed?: number;
}

export const cleanText = (value: unknown): string =>
  String(value ?? "")
    .replace(/\s+/g, " ")
    .trim();

export function limitsFor(platform: string, length: string): number {
  const base = { x: 280, linkedin: 3000, instagram: 2200, telegram: 4096 }[platform] ?? 3000;
  return platform === "x" ? (length === "short" ? 280 : base) : base;
}

export function composePrompt(body: ComposeBody): string {
  const platform = body.platform || "x";
  const limit = limitsFor(platform, body.length || "long");
  const variation = body.seed
    ? "\nاین نسخه باید با نسخه‌ی قبلی متفاوت باشد: قلاب و ترتیب جمله‌ها را عوض کن."
    : "";
  return (
    `یک پست برای ${PLATFORM_LABEL[platform] || platform} بنویس.\n` +
    `لحن: ${TONE_LABEL[body.tone || ""] || body.tone}. طول: ${LENGTH_LABEL[body.length || ""] || body.length} (سقف ${limit} نویسه).\n` +
    `قاعده‌ی این پلتفرم: ${PLATFORM_RULES[platform] || PLATFORM_RULES.x}\n\n` +
    "منبع واقعی (تنها چیزی که مجاز به استناد به آن هستی):\n" +
    `- عنوان/متن: ${cleanText(body.quote).slice(0, 600)}\n` +
    `- نویسنده/کانال: ${cleanText(body.author)} | منبع: ${cleanText(body.source)} | لینک: ${cleanText(body.url)}\n\n` +
    `زاویه‌ی انتخاب‌شده: ${cleanText(body.hook)}\n` +
    `توضیح زاویه: ${cleanText(body.angle)}\n` +
    `چرا الان: ${cleanText(body.why)}\n\n` +
    "قواعد سخت:\n" +
    "1. جمله‌ی اول باید کشش بسازد یا وعده‌ی مشخصی بدهد؛ با «امروز می‌خواهم درباره…» یا «در دنیای امروز» شروع نکن.\n" +
    "2. هر جمله باید از آزمون «خب که چی؟» رد شود؛ جمله‌ی تشریفاتی و پرکننده ننویس.\n" +
    "3. هیچ عدد، تاریخ، نقل‌قول یا ادعای تازه‌ای که در منبع نیست نساز.\n" +
    "4. فارسی طبیعی و محاوره‌ی حرفه‌ای؛ نه اداری، نه کتابی، نه ترجمه‌ای.\n" +
    "5. اگر منبع انگلیسی است، ترجمه‌ی تحت‌اللفظی نکن؛ معنا را به فارسی روان برسان.\n" +
    "6. اسم برند و محصول را دقیق بنویس.\n" +
    "7. هرگز درباره‌ی خودِ تیتر یا خبر حرف نزن («در تیتر»، «این خبر می‌گوید»)؛ مستقیم درباره‌ی موضوع بنویس.\n" +
    "8. یک فراخوان پایان طبیعی، نه «نظر شما چیست؟» تکراری. " +
    (platform === "instagram" ? "اسلایدها را با «۱ —»، «۲ —» و… شماره بگذار." : "") +
    `${variation}\n\n` +
    'خروجی: {"text":"متن نهایی پست"}'
  );
}

const CTA: Record<string, string> = {
  analytic: "اگر برایت مفید بود، برای کسی بفرست که همین تصمیم را دارد.",
  story: "تو اگر جای من بودی چه می‌کردی؟",
  check: "کدام قدم را اول انجام می‌دهی؟",
  ask: "شما چه تجربه‌ای با این موضوع دارید؟",
};

function creditOf(body: ComposeBody): string {
  const bits = [cleanText(body.author), cleanText(body.source)].filter(Boolean);
  const url = cleanText(body.url);
  if (!bits.length && !url) return "";
  return ["منبع: " + bits.join(" · "), url].filter(Boolean).join("\n");
}

/** Keep a quote from the original headline short enough to read in a post. */
function quoteOf(body: ComposeBody, max = 150): string {
  const raw = cleanText(body.quote);
  if (!raw) return "";
  if (raw.length <= max) return raw;
  return raw.slice(0, max).replace(/\s+\S*$/, "") + "…";
}

/**
 * The structural draft: it must be publishable even when the model is down.
 * It only reuses what the digest already holds (hook, why, evidence headline),
 * so it never states a number the source did not state. The angle field is an
 * instruction to the creator ("رشته‌ای از تنش بساز"), so it never goes into the
 * post copy where a reader would see an order instead of a sentence.
 */
export function localDraft(body: ComposeBody): string {
  const platform = body.platform || "x";
  const tone = body.tone || "analytic";
  const length = body.length || "long";
  const hook = cleanText(body.hook) || quoteOf(body);
  const why = cleanText(body.why);
  const quote = quoteOf(body);
  const credit = creditOf(body);
  const cta = CTA[tone] ?? "اگر برایت مفید بود، برای کسی بفرست که همین تصمیم را دارد.";
  const brief = length === "short";
  const fact = quote && quote !== hook ? `آنچه منبع گزارش می‌دهد: «${quote}»` : "";

  if (platform === "x") {
    const tweets = [hook, why, brief ? "" : fact, cta, cleanText(body.url)];
    const unique = Array.from(
      new Set(tweets.filter((row): row is string => Boolean(cleanText(row))).map((row) => row.trim()))
    );
    return unique.map((row) => trimTweet(row)).join("\n\n——\n\n");
  }

  if (platform === "linkedin") {
    const paragraphs = [hook, why, brief ? "" : fact, cta].filter((row): row is string =>
      Boolean(cleanText(row))
    );
    return `${paragraphs.join("\n\n")}${credit ? `\n\n${credit}` : ""}`;
  }

  if (platform === "telegram") {
    const lines = [`📌 ${hook}`, why ? `🔎 ${why}` : ""];
    if (!brief && fact) lines.push(`🗞 ${fact}`);
    lines.push(`💬 ${cta}`);
    if (credit) lines.push(`🔗 ${credit.replace(/\n/g, " · ")}`);
    return lines.filter((row) => Boolean(cleanText(row))).join("\n\n");
  }

  const slides: string[] = [`۱ — ${hook}`];
  if (why) slides.push(`۲ — ${why}`);
  if (!brief && fact) slides.push(`${fa(slides.length + 1)} — ${fact}`);
  slides.push(`${fa(slides.length + 1)} — ${cta}`);
  return slides.filter((row) => Boolean(cleanText(row))).join("\n\n");
}

/** A single tweet is capped at the platform ceiling, on a word boundary. */
export function trimTweet(text: string, limit = 280): string {
  const value = cleanText(text);
  if (value.length <= limit) return value;
  const slice = value.slice(0, limit - 1);
  const cut = Math.max(slice.lastIndexOf("."), slice.lastIndexOf("؟"), slice.lastIndexOf(" "));
  return (cut > limit * 0.55 ? slice.slice(0, cut) : slice).trim() + "…";
}

export const COMPOSED_KEYS = ["text", "post", "output", "content"] as const;

/** The model answers JSON, sometimes in a code fence, sometimes with prose. */
export function parseComposed(raw: unknown, keys: readonly string[] = COMPOSED_KEYS): string {
  let text = String(raw ?? "").trim();
  if (text.startsWith("```")) {
    text = text.replace(/^```[a-zA-Z]*\s*/, "").replace(/\s*```$/, "");
  }
  const start = text.indexOf("{");
  const end = text.lastIndexOf("}");
  if (start >= 0 && end > start) {
    try {
      const obj = JSON.parse(text.slice(start, end + 1)) as Record<string, unknown>;
      for (const key of keys) {
        const value = obj[key];
        if (typeof value === "string" && value.trim()) return value.trim();
      }
    } catch {
      /* not JSON: the raw text is still a usable answer */
    }
  }
  return text;
}

/**
 * A model answer is only usable when it is Persian, not a repeat of the prompt
 * and not absurdly longer than the platform limit. Otherwise keep the draft.
 */
export function usableAnswer(text: string, limit: number): boolean {
  const value = cleanText(text);
  if (value.length < 40) return false;
  const persian = (value.match(/[\u0600-\u06FF]/g) || []).length;
  if (persian < 30) return false;
  if (value.length > limit * 2.2) return false;
  if (/^\s*\{|"text"\s*:/.test(value)) return false;
  return true;
}

/** Cut on a sentence boundary so a long answer still reads like a post. */
export function trimToLimit(text: string, limit: number): string {
  if (text.length <= limit) return text;
  const slice = text.slice(0, limit);
  const cut = Math.max(slice.lastIndexOf("."), slice.lastIndexOf("؟"), slice.lastIndexOf("!"));
  if (cut > limit * 0.6) return slice.slice(0, cut + 1);
  return slice.replace(/\s+\S*$/, "") + "…";
}

/** X counts tweets, every other platform is one block. */
export function tweetParts(text: string): string[] {
  return text
    .split(/\n?\s*——\s*\n?/u)
    .map((row) => row.trim())
    .filter(Boolean);
}
