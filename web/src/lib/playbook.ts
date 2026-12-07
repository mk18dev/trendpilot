/**
 * How an angle is actually shipped. The engine gives a format; this file says
 * what that format means in practice, so "چه شکلی پیاده کنم؟" has an answer
 * that is not invented per idea. Nothing here claims a number or a fact.
 */

export type Family = "analysis" | "practical" | "story" | "visual";
export type Goal = "reach" | "authority" | "growth" | "community";

export const FAMILY: Record<Family, { fa: string; en: string; hint: string }> = {
  analysis: { fa: "تحلیلی", en: "ANALYSIS", hint: "شاهد، مقایسه، نتیجه" },
  practical: { fa: "عملی", en: "PRACTICAL", hint: "قدم، ابزار، نتیجه" },
  story: { fa: "روایی", en: "STORY", hint: "تجربه، لحظه، درس" },
  visual: { fa: "بصری", en: "VISUAL", hint: "اسلاید، ریل، تصویر" },
};

export const GOAL: Record<Goal, { fa: string; en: string; hint: string }> = {
  reach: { fa: "دیده‌شدن", en: "REACH", hint: "بیشترین بازدید و بازنشر" },
  authority: { fa: "اعتبار", en: "AUTHORITY", hint: "تثبیت تخصص و تحلیل" },
  growth: { fa: "رشد و فروش", en: "GROWTH", hint: "لید، ثبت‌نام، تصمیم خرید" },
  community: { fa: "جامعه", en: "COMMUNITY", hint: "گفت‌وگو و وفاداری مخاطب" },
};

export const FORMAT_FAMILY: Record<string, Family> = {
  analysis: "analysis",
  teardown: "analysis",
  prediction: "analysis",
  contrarian: "analysis",
  casestudy: "analysis",
  roundup: "analysis",
  myth: "analysis",
  checklist: "practical",
  list: "practical",
  post: "practical",
  thread: "practical",
  story: "story",
  quote: "story",
  carousel: "visual",
  reel: "visual",
};

export const FORMAT_GOAL: Record<string, Goal> = {
  analysis: "authority",
  teardown: "authority",
  prediction: "authority",
  contrarian: "reach",
  casestudy: "growth",
  roundup: "community",
  myth: "authority",
  checklist: "growth",
  list: "reach",
  post: "community",
  thread: "reach",
  story: "authority",
  quote: "reach",
  carousel: "reach",
  reel: "reach",
};

export function familyOf(format: string | undefined): Family {
  return FORMAT_FAMILY[format ?? ""] ?? "analysis";
}

export function goalOf(format: string | undefined): Goal {
  return FORMAT_GOAL[format ?? ""] ?? "authority";
}

/** Minutes of work, not reading time: says how heavy the format really is. */
export const FORMAT_EFFORT: Record<string, number> = {
  post: 10,
  quote: 10,
  checklist: 15,
  list: 15,
  roundup: 20,
  thread: 25,
  analysis: 30,
  contrarian: 30,
  myth: 30,
  prediction: 30,
  story: 35,
  casestudy: 45,
  teardown: 45,
  carousel: 40,
  reel: 50,
};

export function effortOf(format: string | undefined): number {
  return FORMAT_EFFORT[format ?? ""] ?? 30;
}

export const PLAYBOOK: Record<string, string[]> = {
  thread: [
    "توییت اول را طوری بنویس که اگر کسی فقط همان را خواند، ارزشش را برده باشد.",
    "هر توییت یک فکر مستقل؛ ۵ تا ۷ توییت کافی است و بین‌شان خط «——» بگذار.",
    "توییت آخر: منبع و یک پرسش مشخص؛ «نظر شما چیست؟» را کنار بگذار.",
  ],
  analysis: [
    "خط اول را با نتیجه یا تناقض شروع کن، نه با مقدمه.",
    "یک پاراگراف شاهد بیاور: چه اتفاقی افتاد و از کجا می‌دانیم.",
    "یک نکتهٔ قابل اجرا برای خواننده + یک پرسش دقیق در پایان.",
  ],
  teardown: [
    "یک محصول یا تصمیم مشخص را بردار و اجزایش را جدا کن.",
    "برای هر جزء: چه می‌کند، چه هزینه‌ای دارد، چه چیزی را قربانی می‌کند.",
    "جمع‌بندی: چه کسی باید کپی کند و چه کسی نه.",
  ],
  checklist: [
    "هر مورد را با فعل امری بنویس تا قابل اجرا باشد.",
    "۵ تا ۷ مورد کافی است؛ بیشتر از این خوانده نمی‌شود.",
    "یک مورد «تلهٔ رایج» اضافه کن که اکثرها در آن می‌افتند.",
  ],
  prediction: [
    "پیش‌بینی را با زمان و نشانهٔ قابل بررسی بنویس.",
    "دو نشانه بگو که اگر دیده شدند یعنی درست بوده است.",
    "ریسک اصلی پیش‌بینی را هم صریح بنویس.",
  ],
  story: [
    "از یک لحظهٔ مشخص شروع کن، نه از خلاصهٔ ماجرا.",
    "یک جزئیات حسی بیاور که فقط خودت می‌دانی.",
    "درس را در یک جمله بگو، بدون نصیحت.",
  ],
  list: [
    "عنوان فهرست باید خودش وعده بدهد و عددش را بگوید.",
    "هر آیتم یک خط + یک دلیل کوتاه.",
    "آخرین آیتم را غیرمنتظره‌ترین بگذار.",
  ],
  casestudy: [
    "وضعیت قبل، تصمیم، نتیجه؛ به همین ترتیب.",
    "فقط عدد یا شاهد واقعی؛ اگر نداری، جایش را خالی بگذار.",
    "بگو در چه شرایطی این راه‌حل جواب نمی‌دهد.",
  ],
  myth: [
    "باور رایج را دقیق و بی‌اغراق نقل کن.",
    "با شاهد ردش کن یا محدودش کن.",
    "یک جایگزین عملی بده، نه فقط نقد.",
  ],
  carousel: [
    "اسلاید اول: قلاب تصویری + یک جمله.",
    "هر اسلاید یک ایده، شماره‌دار، حداکثر ۶ اسلاید.",
    "اسلاید آخر: دعوت به ذخیره یا پاسخ، نه لینک.",
  ],
  reel: [
    "سه ثانیهٔ اول: ادعا یا تناقض، بدون مقدمه.",
    "هر پنج ثانیه یک برداشت تازه؛ زیرنویس اجباری است.",
    "پایان: یک جملهٔ قابل نقل.",
  ],
  quote: [
    "نقل‌قول را دقیق و با منبع بیاور، بدون برش گمراه‌کننده.",
    "یک پاراگراف توضیح بده چرا این جمله الان مهم است.",
    "نظر خودت را جدا و با احتیاط اضافه کن.",
  ],
  roundup: [
    "۳ تا ۵ مورد، هر کدام با یک خط دلیل برای بودنش.",
    "معیار انتخاب را بگو تا فهرست دلبخواهی به نظر نرسد.",
    "یک مورد کم‌دیده‌شده را برجسته کن.",
  ],
  post: [
    "یک ادعا، یک شاهد، یک نتیجه.",
    "زیر ۵۰۰ نویسه بمان و جملهٔ اول را تیز کن.",
    "پایان را قابل پاسخ بگذار.",
  ],
  contrarian: [
    "اول بگو اکثریت چه می‌گوید، در یک جمله.",
    "بگو کجا اشتباه می‌کند؛ با شاهد، نه با لحن.",
    "جایگزین مشخص پیشنهاد بده.",
  ],
};

export function playbookFor(format: string | undefined): string[] {
  return PLAYBOOK[format ?? ""] ?? PLAYBOOK.post ?? [];
}

/** Platform-specific glue: what changes between the same idea on X and LinkedIn. */
export const PLATFORM_STEPS: Record<string, string> = {
  x: "۹۰ نویسهٔ اول را تیز کن؛ اگر رشته است، هر توییت را مستقل و قابل نقل بنویس.",
  linkedin: "خط اول قلاب، بعد یک خط خالی؛ پاراگراف‌های دو-سه خطی و بدون بولت تزئینی.",
  instagram: "اسلاید اول بدون متن زیاد؛ هر اسلاید یک جمله و شمارهٔ واضح داشته باشد.",
  telegram: "خطوط کوتاه، حداکثر یک ایموجی در هر بخش، منبع در انتها.",
};
