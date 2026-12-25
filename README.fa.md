<p align="center">
  <img src="docs/brand/banner.svg" alt="TrendPilot - ترند داغ، با شاهد و عدد">
</p>

<div align="center">

# TrendPilot

**ترند داغ، با شاهد و عدد** · *رادار ترند روزانه برای کریتورها*

[English](README.md) · [فارسی](README.fa.md)

![tests](https://img.shields.io/badge/tests-271-23D4D4?style=flat-square)
![version](https://img.shields.io/badge/version-0.2.0-23D4D4?style=flat-square)
![live](https://img.shields.io/badge/live-online-23D4D4?style=flat-square)
![license](https://img.shields.io/badge/license-MIT-8C9B9F?style=flat-square)

</div>

هر صبح TrendPilot کانال‌های عمومی تلگرام، آپلودهای یوتیوب، ردیت، Hacker News، گیت‌هاب، گوگل ترندز، گوگل نیوز، فیدهای RSS و پروفایل‌های عمومی X، لینکدین و اینستاگرام را می‌خواند. پست‌ها را به موضوع خوشه می‌کند، هر موضوع را از سرعت تعامل، تازگی، پوشش چندمنبعی و تناسب با حوزه‌ات امتیاز می‌دهد، و دیجستی از ایده‌های پست می‌نویسد: قلاب، زاویه، فرمت و شاهدی که پشت هر کدام است. خط فرمان روی پایتون ۳٫۱۱ یا بالاتر با صفر وابستگی زمان اجرا (فقط کتابخانهٔ استاندارد و SQLite) کار می‌کند، و همین دیجست اپ React و یک PWA نصب‌شدنی را هم تغذیه می‌کند.

## 📊 وضعیت

| | | |
|---|---|---|
| 📦 نسخه | `0.2.0`، همان مقدار [`VERSION`](VERSION) | یک عدد |
| 🧪 تست | ۲۷۱ تست، همه سبز | یک دستور |
| 🐍 محیط | پایتون ۳٫۱۱ یا بالاتر با صفر وابستگی زمان اجرا (کتابخانهٔ استاندارد و SQLite)؛ اپ React فقط برای ساخت به Node 22.12 یا بالاتر نیاز دارد | یک زبان |
| ⚡ نقطهٔ ورود | `python -m trendpilot init`، بعد `collect` و `digest --print` | یک دستور |
| 📥 ورودی | پست‌ها و فیدهای عمومی از یازده نوع منبع؛ کوکی سشن مرورگر روی همان ماشینی می‌ماند که home runner را اجرا می‌کند و هیچ‌وقت به سرور فرستاده یا در دیتابیس ذخیره نمی‌شود | SQLite محلی یا JSON کش‌شده |

📌 **ادعا نمی‌شود:** امتیاز ترند پیش‌بینی بازدید نیست، و کارتی که نقل‌قول، نشانی و تاریخ عمومی ندارد شاهد حساب نمی‌شود.

## 🌐 زنده

[![trendpilot-eight.vercel.app](docs/brand/live.svg)](https://trendpilot-eight.vercel.app)

🌐 **زنده** · [trendpilot-eight.vercel.app](https://trendpilot-eight.vercel.app) · اپ React که از دیجست روزانه منتشر می‌شود؛ آینهٔ ایستای GitHub Pages هم [mk18dev.github.io/trendpilot](https://mk18dev.github.io/trendpilot/) است.

اسنپ‌شات منتشرشدهٔ ۲۰۲۶-۱۲-۲۵ سی‌وشش ایده در ۸ موضوع دارد: هر ۳۶ ایده نشانی، نقل‌قول یکتا و تاریخ دارند و ۴ موضوع از بیش از یک پلتفرم آمده‌اند. این عدد خواندن یک روز است، نه یک ثابت؛ خط لوله هر روز آن را از نو می‌سازد و صفحهٔ زنده همیشه آخرین دیجست پذیرفته‌شده را نشان می‌دهد.

## 🧭 این چیست

<p align="center">
  <img src="docs/brand/about.png" alt="صفحهٔ اصلی TrendPilot: انتخاب‌های امروز، موضوع‌ها و گیج امتیاز">
</p>

TrendPilot یک رادار روزانهٔ محلی‌اول برای کسانی است که در شبکه‌های اجتماعی منتشر می‌کنند. آنچه منابع عمومی از قبل نشان می‌دهند جمع می‌کند، پست‌هایی را که دربارهٔ یک خبرند گروه می‌کند، هر موضوع را با فرمولی که در همین فایل می‌خوانی امتیاز می‌دهد، و ایده‌های پست را با جملهٔ منبع، لینک و تاریخ پشت هر کارت چاپ می‌کند. بدون آدم روی لپ‌تاپ، روی VPS با داکر یا در GitHub Actions اجرا می‌شود، و همان خط لوله هم سایت ایستا و هم اپ React را منتشر می‌کند.

سر باز می‌زند از اینکه حدس را به جای اندازه‌گیری جا بزند. منبعی که شمارندهٔ عمومی ندارد روی lift خنثی می‌ماند و به‌جای ضریب ساختگی پوشش خبری نشان می‌دهد، تعامل گم‌شده هیچ‌وقت از هوا پر نمی‌شود، منبع خراب صریح `degraded` یا `blocked` گزارش می‌شود، و ranker بازخورد تا وقتی دست‌کم پنج پست واقعی ثبت نشود هیچ ضریبی اعمال نمی‌کند.

- 🧩 **قطعه‌ها** · collectorها در `trendpilot/collectors/`، موتور امتیاز در `trendpilot/engine/`، تحویل در `trendpilot/delivery/`، API و پوستهٔ PWA در `trendpilot/api/`، اپ React در `web/` و اسکریپت‌های انتشار و گیت در `scripts/`.
- 🔁 **حلقه** · هر روز ساعت ۰۳:۰۰ UTC (۰۶:۳۰ تهران) سه تلاش کرون گیت‌هاب جمع می‌کند، امتیاز می‌دهد، می‌سازد و می‌سنجد، سایت Pages را منتشر می‌کند و اپ React را مستقر می‌کند؛ `scripts/needs_run.py` تلاش‌های بعدی را بی‌اثر می‌کند اگر دیجست امروز سالم و منتشرشده باشد.
- 🚫 **امتناع** · هرگز دادهٔ گم‌شده را به عدد تبدیل نمی‌کند: منبع بی‌تعامل عمومی `lift = 1.0` می‌ماند و پوشش نشان می‌دهد، ایدهٔ بی‌نقل‌قول یا بی‌نشانی پیش از انتشار حذف می‌شود، و دیجست با تاریخ دیروز یا منابع تازهٔ کم از دروازهٔ انتشار رد نمی‌شود.

### معماری

```text
Collectors (one plugin per source)
   telegram_web | youtube | reddit | hackernews | github
   google_trends | google_news | rss
   x | instagram | linkedin  ──► jobs queue ──► home runner
        │
        ▼
Normalizer: RawItem (platform, external_id, text, created_at, engagement)
        │
        ▼
SQLite  ── items, jobs, digests, feedback, sources, runs
        │
        ▼
Engine
   topics.py   tokenize + tf-idf
   cluster.py  greedy overlap over rare shared terms, time window
   trend.py    velocity ÷ platform baseline, corroboration, recency, niche
   ranker.py   calibrate platform/format lift from real post feedback
   ideas.py    format library + hooks (fa/en)
   llm.py      optional rewrite through any OpenAI-compatible endpoint
        │
        ▼
Delivery: digests/YYYY-MM-DD.md + JSON + Telegram + dashboard
        │
        ▼
Feedback: thumb in the app → local queue → JSON export → `python -m trendpilot feedback --file`
```

### چرا خوشه‌بندی با واژه و نه embedding

مدل embedding محلی یعنی دانلود ۱۰۰ تا ۵۰۰ مگابایتی و یک سؤال GPU. اشتراک واژه‌های کم‌تکرار در یک پنجرهٔ زمانی ضعیف‌تر است، اما قابل توضیح: هر خوشه دقیقاً می‌گوید با چه واژه‌هایی شکل گرفته. برای دیجستی که قرار است آدم به آن اعتماد کند، این مزیت بزرگ‌تری است.

### فرمول امتیاز ترند

```text
velocity   = engagement_value / max(age_hours, 1)
baseline   = median(velocity) per platform over 7 days
lift       = 1 + velocity / baseline        # 1.0 means "same as usual", never zero
audience   = 0.6×max(platform_weights) + 0.4×mean(platform_weights)
score      = lift^0.6 × (1 + √platforms) × 0.5^(newest_age/18h) × (0.5 + niche) × audience × 25
```

سقف امتیاز ۱۰۰ است. وزن هر پلتفرم در `[ranking.platform_weights]` است: X، اینستاگرام و لینکدین بالای ۱ و ردیت و گوگل‌نیوز پایین ۱، پس موضوعی که از پلتفرمی می‌آید که خودت در آن منتشر می‌کنی می‌تواند با یک موضوع خبری هم‌اندازه رقابت کند. `engagement_value` در `trendpilot/models.py` این‌طور تعریف شده: views + 3×likes + 4×comments + 5×shares + votes.

**شفافیت عدد:** فیدهایی مثل RSS و گوگل‌نیوز شمارندهٔ تعامل عمومی ندارند. برای آن‌ها `lift` روی ۱٫۰ می‌ماند و دیجست به‌جای ضریب ساختگی، پوشش خبری و تعداد منبع را نشان می‌دهد. پس امتیاز بالا یعنی یا جهش تعامل واقعی، یا پوشش چندمنبعی؛ نه عددی از هوا.

### کالیبراسیون با بازخورد واقعی

هر ایده در دیجست شناسه دارد (`#42`). عملکرد بعد از انتشار دو جور ثبت می‌شود: با دکمهٔ «کاربردی / ضعیف» در اپ و فرم «ثبت عملکرد پست» (ایمپرشن، لایک، کامنت، شیر) و دکمهٔ «برون‌بری بازخورد» که با `feedback --file` وارد می‌شود؛ یا از خط فرمان:

```bash
python -m trendpilot feedback --idea-id 42 --platform x --impressions 12000 --likes 240
```

ورود دوبارهٔ یک فایل ردیف تکراری نمی‌سازد. `ranker.py` نرخ تعامل وزنی (`likes + 2×comments + 3×shares ÷ impressions`) را با میانهٔ همهٔ پست‌ها مقایسه می‌کند نه ایمپرشن خام، تا حساب بزرگ‌تر با تعامل کمتر فقط با اندازه برنده نشود. اگر فقط ایمپرشن ثبت شده باشد و هیچ تعاملی نباشد، به `reach` برمی‌گردد تا همهٔ پلتفرم‌ها «دقیقاً متوسط» اعلام نشوند.

- زیر ۵ پست: هیچ ضریبی اعمال نمی‌شود و اطمینان `low` می‌ماند.
- ۵ پست: گروه‌هایی که دست‌کم ۲ نمونه دارند ضریب می‌گیرند و اطمینان `medium` می‌شود.
- ۲۰ پست: اگر هم پلتفرم و هم فرمت شاهد داشته باشند، اطمینان `high` می‌شود.
- ضریب هر گروه بین ۰٫۷ و ۱٫۵ محدود است و به میانه کشیده می‌شود.
- رأی «کاربردی / ضعیف» هم شمرده می‌شود: فرمتی که ۴ رأی هم‌جهت دارد حداکثر ±۱۰٪ به امتیاز اضافه یا کم می‌کند؛ یک رأی تنها هیچ اثری ندارد.
- اگر ایمپرشن مخفی باشد، از لایک، کامنت و شیر (۲۰ / ۵۰ / ۸۰) سیگنال تقریبی ساخته می‌شود.

### شاهد بدون تکرار

وقتی شش رسانه یک خبر را پوشش می‌دهند، دیجست یک شاهد نشان می‌دهد نه شش نسخه. دو تیتر یک روایت حساب می‌شوند اگر واژه‌هایشان هم‌پوشانی بالا داشته باشد، یا یک واژهٔ کم‌تکرار مشترک (مثل `sabotage`) به‌همراه یک واژهٔ مشترک دیگر داشته باشند. شاهدها هم باید حداقل دو واژه از سه واژهٔ اصلی موضوع را داشته باشند تا خبر بی‌ربط وارد بخش شاهد نشود.

## ⚙ چطور کار می‌کند

پنج مرحله پست‌های یک روز را از منابع عمومی به دیجست تأییدشده می‌رسانند. هر مرحله یک خروجی ماندگار می‌نویسد (ردیف‌های SQLite، دیجست Markdown و JSON، سایت ایستا، باندل React) تا خرابی بعد از اجرا قابل بررسی باشد نه حدس. مدل اختیاری است: وقتی endpoint سازگاری تنظیم نشده باشد، سازندهٔ محلی باز هم همهٔ ایده‌ها را می‌نویسد و `engine` علامت می‌زند؛ وقتی مدل تنظیم شده باشد، برای هر موضوع یک درخواست جدا می‌رود تا جابه‌جایی شماره‌ها ایده را به موضوع اشتباه نچسباند.

| گام | فایل | چه چیزی را تعیین می‌کند |
|---|---|---|
| 1️⃣ | `trendpilot/collectors/` | هر منبع یک پلاگین با قرارداد مشترک است؛ منبع خراب خودش را `degraded` یا `blocked` می‌کند و بقیه را نمی‌خواباند. |
| 2️⃣ | `trendpilot/models.py`، `trendpilot/db.py` | پست‌ها را به `RawItem` نرمال می‌کند و ردیف‌های بدون تکرار را در SQLite (WAL) در جدول‌های `items`، `jobs`، `digests`، `feedback`، `sources` و `runs` نگه می‌دارد. |
| 3️⃣ | `trendpilot/engine/topics.py`، `cluster.py`، `trend.py` | توکن‌سازی، خوشه‌بندی با واژه‌های کم‌تکرار مشترک در پنجرهٔ زمانی، و امتیاز از سرعت تعامل، خط پایهٔ پلتفرم، تأیید متقابل، تازگی و تناسب حوزه. |
| 4️⃣ | `trendpilot/engine/ideas.py`، `llm.py`، `ranker.py` | سه زاویه برای هر موضوع می‌سازد، استناد و متن را می‌سنجد، و ضریب پلتفرم و فرمت را از بازخورد واقعی کالیبره می‌کند. |
| 5️⃣ | `trendpilot/delivery/digest.py`، `scripts/check_digest.py`، `scripts/site_build.py`، `web/` | Markdown و JSON می‌نویسد، تاریخ، موضوع‌ها، منابع تازه و استنادها را اعتبارسنجی می‌کند، بعد آینهٔ Pages و اپ React را منتشر می‌کند. |

### منابع و واقعیت هر کدام

| منبع | روش | کلید لازم | از IP دیتاسنتر | وقتی شبکه بلاک است |
|---|---|---|---|---|
| Telegram | `t.me/s/<channel>` | خیر | معمولاً کار می‌کند | پل `translate.goog` |
| YouTube | RSS کانال، بعد HTML کانال (`ytInitialData`) | خیر | بله | پل + پارس HTML |
| Reddit | JSON عمومی، بعد Arctic Shift | خیر | بله (با UA مناسب) | Arctic Shift، آینهٔ عمومی |
| Hacker News | Firebase API، با fallback به RSS | خیر | بله | RSS |
| GitHub | Search API | اختیاری (توکن برای سقف بالاتر) | بله | — |
| Google Trends | RSS روزانه | خیر | بله | — |
| Google News | RSS جست‌وجو | خیر | بله | — |
| RSS | هر فید | خیر | بله | — |
| X (عمومی) | پروفایل مهمان؛ microdata داخل `<article>` | خیر | از پل | پل `translate.goog` |
| LinkedIn (عمومی) | گراف JSON-LD پروفایل | خیر | بله | — |
| Instagram (عمومی) | آینهٔ عمومی RSSHub + oEmbed | خیر | بله | آینهٔ RSSHub دیگر |
| X / Instagram / LinkedIn (سشن) | مرورگر + home runner | کوکی سشن | **خیر** | سشن لازم است |

`needs_session = True` یعنی collector فقط job در صف می‌گذارد و خودش هیچ صفحه‌ای نمی‌خواند.

### مسیر عمومی: سه پلتفرم بدون هیچ سشن

صفحه‌ای که به یک بازدیدکنندهٔ ناشناس نشان داده می‌شود همان چیزی است که خوانده می‌شود، و برای دیجست کافی است:

| پلتفرم | چه چیزی واقعاً می‌آید | چه چیزی نمی‌آید |
|---|---|---|
| X | متن پست، زمان دقیق، ویو، لایک، ریپلای، ریپست، نمایش نام نویسنده | ایمپرشن، سِیو، دموگرافیک مخاطب |
| LinkedIn | تیتر نوشتهٔ بلند، تاریخ انتشار، تعداد لایک | بازدید، کامنت به‌تفکیک، ایمپرشن |
| Instagram | کپشن کامل، لینک پست و تاریخ انتشار از RSSHub، تأیید با oEmbed | لایک، سِیو، بازدید، ایمپرشن |

X هر پروفایل عمومی را برای مهمان با microdata می‌سازد (`itemid="https://x.com/<user>/status/<id>"`) و همان بلوک `interactionStatistic` را هم دارد، پس تعداد لایک و ریپست عدد واقعی است نه تخمین. شمارندهٔ فالوور نویسنده هم در همان مقاله است و با `interactionType` از تعامل پست جدا می‌شود. لینکدین برای هر پروفایل یک گراف JSON-LD دارد که نودهای `Article` آن نوشته‌های خود فرد است: تیتر، `datePublished` و `LikeAction`. اینستاگرام سخت‌ترین سه‌تاست: خود شبکه در دسترس نیست، پروکسی گوگل ۴۰۰ یا ۴۲۹ می‌دهد و viewerهای عمومی ۴۰۳، ۴۲۹ یا پوستهٔ جاوااسکریپت برمی‌گردانند. درِ باز یک آینهٔ عمومی RSSHub است که پروفایل را به RSS با کپشن کامل، لینک پست و تاریخ انتشار در یک درخواست برای هر حساب تبدیل می‌کند؛ اگر آینه سرد باشد یا ۵۰۳ بدهد، منبع `degraded` علامت می‌خورد و یک بار retry می‌شود.

### پل `translate.goog`

اگر `t.me` یا `youtube.com` روی شبکه‌ات بلاک باشد، درخواست خودکار از خوانندهٔ `*.translate.goog` گوگل رد می‌شود (`https://t-me.translate.goog/s/durov?...`). نه کلید می‌خواهد نه حساب؛ گوگل همان صفحه را می‌آورد و TrendPilot پارسش می‌کند. با `network.bridge = false` خاموش می‌شود و پیش‌فرض روشن است (`network.bridge = true`). هر میزبانی که یک بار درخواست را رد کند، ۳۰ دقیقه مستقیم امتحان نمی‌شود تا اجرا کند نشود.

### وضعیت منابع چهار حالت دارد

| وضعیت | معنی |
|---|---|
| `healthy` | داده آمد، بدون خطا |
| `degraded` | داده آمد ولی بعضی هدف‌ها خطا دادند (یا آینه ۴۲۹ داد) |
| `blocked` | هیچ داده‌ای نیامد به‌خاطر شبکه، کپچا یا بلاک |
| `empty` | درخواست موفق بود ولی پستی برنگشت |

اگر شبکه `t.me` یا `youtube.com` را بلاک کند، منبع `blocked` می‌شود و بقیهٔ سیستم ادامه می‌دهد؛ دیجست همان روز این را صریح می‌گوید. در آن حالت روی VPS اجرا کن یا در `[network]` پروکسی بگذار. پنج منبع رایج مسیر دوم آماده دارند و بدون هیچ کلیدی سبز می‌شوند: تلگرام از پل `t-me.translate.goog`، یوتیوب از صفحهٔ کانال از پل، ردیت از `arctic-shift.photon-reddit.com`، X از microdata پروفایل مهمان، لینکدین از گراف JSON-LD و اینستاگرام از آینهٔ عمومی RSSHub.

### Home runner

روی ماشینی که IP خانگی و سشن مرورگر دارد:

```bash
pip install playwright
playwright install chromium
python -m trendpilot runner --login x
python -m trendpilot runner --server http://VPS:8080 --token XXX
```

پروفایل مرورگر در `data/runner-profile` می‌ماند، پس ورود تکرار نمی‌شود. اگر runner خاموش باشد فقط همان سه منبع سشن‌دار دیرتر به‌روز می‌شوند؛ بقیهٔ سیستم کار می‌کند.

### پیکربندی

`config.toml` را از `config.example.toml` کپی کن (یا `init` اجرا کن). مهم‌ترین کلیدها:

| کلید | معنی |
|---|---|
| `app.output_language` | `fa` یا `en` برای قلاب‌ها و متن دیجست |
| `app.calendar` | `jalali` (پیش‌فرض) برای تاریخ شمسی در تلگرام و داشبورد؛ `gregorian` برای تاریخ ISO |
| `app.niche_exploration` | سهم موضوع‌های خارج از حوزه‌های تعریف‌شده (پیش‌فرض ۰٫۱۵) |
| `niches` | وزن هر حوزه؛ با تغییر این جدول محتوا از AI engineering فراتر می‌رود بدون دست زدن به کد |
| `collectors.*.enabled` | روشن و خاموش کردن هر منبع |
| `collectors.x_public.accounts` | حساب‌های X که بدون سشن خوانده می‌شوند |
| `collectors.linkedin_public.people` | پروفایل‌های لینکدین برای مسیر عمومی |
| `collectors.instagram_public.accounts` | حساب‌های اینستاگرام که از آینه‌های RSSHub خوانده می‌شوند |
| `collectors.instagram_public.rsshub` | آدرس آینه‌های RSSHub به ترتیب امتحان |
| `collectors.instagram_public.topics` | موضوع‌هایی که برای یافتن لینک پست اینستاگرام جست‌وجو می‌شوند |
| `digest.topics` | تعداد موضوع در خروجی |
| `digest.exploration_slots` | چند موضوع خارج از حوزه اجازهٔ ورود به دیجست دارند (پیش‌فرض ۱) |
| `ranking.platform_weights` | وزن هر پلتفرم در امتیاز؛ بالای ۱ برای پلتفرم‌هایی که خودت در آن‌ها منتشر می‌کنی |
| `llm.enabled` | روشن کردن بازنویسی قلاب و ایده با مدل |
| `network.proxy` | پروکسی خروجی وقتی شبکه‌ات تلگرام، یوتیوب یا ردیت را بلاک می‌کند |
| `delivery.telegram.enabled` | ارسال دیجست به تلگرام |
| `delivery.telegram.proxy` | پروکسی مخصوص ارسال (اگر خالی باشد از `network.proxy` استفاده می‌شود). پروکسی `socks5h://` از طریق `curl` ارسال می‌شود |

کلیدها از محیط هم خوانده می‌شوند: `TELEGRAM_BOT_TOKEN`، `TELEGRAM_CHAT_ID`، `TELEGRAM_PROXY`، `OPENAI_API_KEY` یا `OPENROUTER_API_KEY`، و `TRENDPILOT_TOKEN`.

### زبان خروجی و تلگرام

`output_language = "fa"` قلاب‌های فارسی می‌دهد و `"en"` انگلیسی. خود تحلیل (امتیاز، شاهد، پلتفرم) مستقل از زبان است. ارسال دستی: `python -m trendpilot digest --send`. ربات باید در کانال یا گروه ادمین باشد؛ `chat_id` می‌تواند `@username` یا شناسهٔ عددی باشد. قالب تلگرام در `trendpilot/delivery/telegram_format.py` است: یک پیام HTML با تیتر ایموجی‌دار، سه انتخاب با قلاب، و برای هر موضوع یک خط امتیاز، یک قلاب و لینک کوتاه منبع. کل دیجست در یک پیام جا می‌شود (سقف ۳۶۰۰ نویسه) و هیچ بلوکی وسط دو پیام نمی‌شکند. برای لینک داشبورد، `delivery.telegram.dashboard_url` را ست کن.

### دستورهای API

| متد | مسیر | کار |
|---|---|---|
| GET | `/` | اپ موبایل (PWA) |
| GET | `/app.js`، `/style.css`، `/sw.js`، `/manifest.webmanifest`، `/content.json`، `/icons/*`، `/fonts/*` | پوستهٔ اپ |
| GET | `/api/health` | سلامت و شمارش |
| GET | `/api/digest?day=YYYY-MM-DD` | دیجست ذخیره‌شده |
| GET | `/api/feeds` | شمارش هر منبع |
| GET | `/api/feed/<key>?limit=40` | تازه‌ترین آیتم‌های یک منبع |
| POST | `/api/compose` | ساخت متن پست (بدون توکن، فقط same-origin) |
| POST | `/api/translate` | ترجمهٔ فارسی یک پست (بدون توکن، فقط same-origin) |
| POST | `/api/rate` | ثبت «کاربردی / ضعیف» یک ایده (بدون توکن، فقط same-origin) |
| GET | `/api/jobs/next?platform=x` | job بعدی برای runner |
| POST | `/api/jobs/<id>/result` | ثبت نتیجهٔ runner |
| POST | `/api/jobs/<id>/fail` | ثبت خطای runner |
| POST | `/api/run` | اجرای کامل (نیاز به توکن) |
| POST | `/api/feedback` | ثبت ایمپرشن پست واقعی (نیاز به توکن) |

در نسخهٔ ایستا همین مسیرهای خواندن فایل‌اند (`api/digest`، `api/feeds`، `api/feed/<key>`، `api/content`، `api/health`)، و `api/compose` و `api/translate` وجود ندارند چون اپ همان‌جا در مرورگر به مدل وصل می‌شود.

### امنیت

- توکن سرور فقط در هدر `Authorization` پذیرفته می‌شود.
- پاسخ‌های HTML با هدرهای `Content-Security-Policy` (بدون inline script و بدون فریم)، `X-Frame-Options: DENY`، `Referrer-Policy: same-origin` و `Permissions-Policy` می‌آیند؛ همان CSP به‌صورت meta در `index.html` هم هست تا روی GitHub Pages هم اعمال شود.
- نوشتن‌های بی‌توکن (`/api/compose`، `/api/translate`، `/api/rate`) فقط وقتی `Origin` با `Host` یکی باشد پذیرفته می‌شوند و سقف نرخ دارند.
- کوکی سشن هیچ‌وقت به سرور فرستاده نمی‌شود؛ فقط در پروفایل مرورگر روی ماشین runner می‌ماند.
- خروجی شاهد لینک است نه HTML تزریقی؛ داشبورد با `textContent` می‌نویسد.
- توکن ربات تلگرام در فایل کانفیگ یا محیط است، نه در دیتابیس.

## ⚡ شروع سریع

به **پایتون ۳٫۱۱ یا بالاتر** نیاز دارد. خط فرمان هیچ وابستگی زمان اجرایی برای نصب ندارد.

```bash
python -m trendpilot init
python -m trendpilot collect
python -m trendpilot digest --print
```

`init` فایل `config.example.toml` را به `config.toml` کپی می‌کند و دیتابیس SQLite را می‌سازد. `collect` هر منبع روشن را می‌خواند و `digest --print` موضوع‌ها را امتیاز می‌دهد و دیجست Markdown امروز را چاپ می‌کند؛ نمونهٔ واقعی خروجی در [`examples/digest-sample.md`](examples/digest-sample.md) است. برای دیدن کل مسیر بدون اینترنت:

```bash
python -m trendpilot demo
```

دادهٔ دمو با `[SAMPLE DATA]` علامت‌گذاری شده و `meta.demo=true` دارد. برای داشبورد و API روی همین ماشین:

```bash
python -m trendpilot serve
```

روی `http://127.0.0.1:8080` گوش می‌دهد و پوستهٔ PWA نصب‌شدنی را سرو می‌کند. برای اجرای روزانه در ساعت مشخص به‌جای دستی:

```bash
python -m trendpilot scheduler --at 08:00
```

### نسخهٔ میزبانی‌شده و انتشار روزانه

هر روز ساعت ۰۳:۰۰ UTC (۰۶:۳۰ تهران) فایل `.github/workflows/daily.yml` اجرا می‌شود؛ دو کرون دیگر (۰۴:۴۰ و ۰۶:۰۰ UTC) فقط وقتی کار می‌کنند که اجرای اول دیر یا ناقص مانده باشد. آدرس ثابت ایستا `https://mk18dev.github.io/trendpilot/` و اپ React `https://trendpilot-eight.vercel.app` است.

- زمان‌بند گیت‌هاب best-effort است؛ `scripts/needs_run.py` قبل از جمع‌آوری می‌پرسد آیا دیجست امروز سالم و منتشرشده است، پس تلاش‌های بعدی هیچ کاری نمی‌کنند.
- دیتابیس SQLite بین اجراها با `actions/cache` می‌ماند تا پنجرهٔ ۷۲ ساعتهٔ موضوع‌ها خالی نشود.
- پیش از انتشار، `scripts/check_digest.py` تاریخ امروز به وقت تهران، حداقل موضوع، دست‌کم سه منبعی که در ۱۲ ساعت گذشته واقعاً داده آورده‌اند و استنادهای منطبق با دیجست را می‌خواهد؛ جمع‌آوری نیمه‌کاره منتشر نمی‌شود.
- هر شکست یک issue با برچسب `digest-failure` برای هر قطعی باز می‌کند، و اجرای سبز آن را با لینک اجرا می‌بندد.
- ایده‌های مدل برای هر موضوع یک درخواست جدا می‌گیرند؛ کش ترجمه با متن کلید می‌خورد نه URL، چون ورودی‌های گوگل ترندز یک URL مشترک دارند.
- سایت ایستا با `python scripts/site_build.py _site` ساخته می‌شود؛ چون روی HTTPS است، «افزودن به صفحهٔ خانه» در گوشی یک PWA واقعی نصب‌شدنی می‌دهد. بیلد دستی: Actions → daily → Run workflow (برای بازسازی صریح از `reason = force` استفاده کن).

### استقرار روی VPS و داکر

```bash
git clone https://github.com/mk18dev/trendpilot.git
cd trendpilot
cp config.example.toml config.toml
docker compose up -d --build
```

دو سرویس اجرا می‌شوند: `api` (داشبورد و API) و `scheduler` (کار روزانه)؛ دیتابیس در `./data` است. بدون داکر، `python -m trendpilot serve --host 0.0.0.0 --port 8080` را زیر systemd و `python -m trendpilot scheduler --at 08:00` را اجرا کن. برای دسترسی از بیرون reverse proxy با TLS جلویش بگذار و `server.token` را پر کن؛ نوشتن‌ها بدون توکن بسته می‌مانند.

### اپ موبایل (PWA)

همان سرور در `/` یک اپ نصب‌شدنی می‌دهد: پوستهٔ موبایل‌اول با پنج تب «امروز / زاویه‌ها / منابع / استودیو / تنظیمات»، نوار پایین شیشه‌ای، تم روز و شب، کش آفلاین و آیکون اختصاصی. فایل‌ها در `trendpilot/api/web/` هستند، بدون build step و بدون Node.

- **امروز:** انتخاب اول به‌صورت کارت شاخص با گیج امتیاز و برچسب اطمینان، دو انتخاب دیگر روی ریل افقی، آمار روز و موضوع‌های داغ با تعداد پست و منبع.
- **زاویه‌ها:** هر موضوع با سه زاویه (تحلیلی، عملی، روایی)؛ اگر مدل برای موضوعی کمتر از سه ایده بدهد، لایهٔ ساختاری جای خالی را پر می‌کند (تست `test_an_rss_topic_still_fills_three_angles`). انتخاب زاویه همان را به استودیو می‌برد و هر زاویه دکمهٔ «کاربردی / ضعیف» دارد.
- **منابع:** یازده منبع گروه‌بندی‌شده (شبکه‌ها، انجمن‌ها، فنی، خبری) با وضعیت سالم / کهنه / مسدود؛ هر منبع صفحهٔ پست‌هایش را با ترجمهٔ فارسی و دکمهٔ «ساخت متن» باز می‌کند.
- **استودیو:** منبع، زاویه، پلتفرم مقصد، لحن و طول را انتخاب می‌کنی و متن بومی همان پلتفرم ساخته می‌شود. اول داربست محلی فوری نشان داده می‌شود، بعد متن مدل جای آن می‌نشیند؛ برچسب `DRAFT` یا `MODEL` می‌گوید کدام است. شمارندهٔ نویسه و سقف هر پلتفرم (X، لینکدین، تلگرام، اینستاگرام) همان‌جا دیده می‌شود و دکمهٔ کپی دارد.
- **تنظیمات:** وضعیت منابع، تاریخ آخرین اجرا، وضعیت مدل، تم، شمارش بازخورد، برون‌بری JSON، فرم ثبت عملکرد و راهنمای نصب. روی GitHub Pages نوشتن سمت سرور وجود ندارد، پس بازخورد در `localStorage` صف می‌شود و با همان یک فایل JSON وارد می‌شود؛ روی سرور محلی همان ضربه مستقیم به `/api/rate` می‌رود.
- **نصب:** در اندروید دکمهٔ «نصب اپ» یا منوی مرورگر؛ در آیفون از Share → Add to Home Screen. نصب و کش آفلاین فقط روی HTTPS یا `localhost` فعال می‌شود چون Service Worker در HTTP معمولی ثبت نمی‌شود.
- **آزمایش در همان Wi-Fi:** `python -m trendpilot serve --host 0.0.0.0 --port 8080` آدرس LAN را چاپ می‌کند؛ گوشی `http://<lan-ip>:8080` را باز می‌کند. برای نصب پایدار از تونل HTTPS یا VPS استفاده کن.
- **آفلاین:** پوسته توسط `sw.js` و آخرین دیجست توسط `app.js` کش می‌شود؛ وقتی سرور در دسترس نباشد همان نسخه با برچسب «آفلاین» نشان داده می‌شود.
- **آیکون‌ها:** `python scripts/make_icons.py` (فقط کتابخانهٔ استاندارد پایتون، بدون Pillow).

نوتیفیکیشن پوش وجود ندارد؛ یادآور روزانه همان پیام تلگرام است. دکمهٔ «ساخت متن» به `POST /api/compose` می‌زند که توکن اپراتور نمی‌خواهد ولی فقط از همان مبدأ پذیرفته می‌شود (`Origin` باید با `Host` یکی باشد)، چون فقط سهمیهٔ مدل را خرج می‌کند و داده‌ای را تغییر نمی‌دهد. اگر مدل در دسترس نباشد، همان داربست محلی با برچسب `DRAFT` برمی‌گردد.

### اجرای روزانه روی ویندوز (بدون سرور)

```powershell
python -m trendpilot collect
python -m trendpilot digest
```

برای خودکار شدن، یک Scheduled Task روزانه (در این نمونه ۰۸:۰۰) ثبت کن:

```powershell
$py = (Get-Command python).Source
$wd = "C:\path\to\trendpilot"
$act = New-ScheduledTaskAction -Execute "cmd.exe" `
  -Argument "/c cd /d `"$wd`" && `"$py`" -m trendpilot collect >> data\collect.log 2>&1 && `"$py`" -m trendpilot digest >> data\collect.log 2>&1" `
  -WorkingDirectory $wd
Register-ScheduledTask -TaskName "TrendPilot Daily" -Action $act `
  -Trigger (New-ScheduledTaskTrigger -Daily -At 08:00) -Force
```

لاگ در `data/collect.log` و دیجست در `data/digests/YYYY-MM-DD.md` می‌نشیند.

### اپ React و Vercel

اپی که خواننده در `/today` باز می‌کند یک باندل React + Vite + TypeScript در `web/` است و یک اسنپ‌شات JSON ثابت از `public/data/` می‌خواند. پوشی که `web/**` را عوض کند `web.yml` را اجرا می‌کند: lint، کنتراست توکن‌ها، typecheck، vitest با پوشش، build، بودجهٔ باندل، بررسی پوستهٔ PWA، Playwright، بعد استقرار تولیدی و تست دود زنده. وقتی `daily.yml` تمام می‌شود، job به‌نام `web` دیجست منتشرشده را می‌کشد، هر موضوع را به سه زاویهٔ کامل باز می‌کند، از نو می‌سازد، اسنپ‌شات داده را کامیت می‌کند و همان خروجی را مستقر می‌کند. هر دو workflow گروه هم‌زمانی `vercel-production` دارند تا دو انتشار برای یک alias مسابقه ندهند. انتشار با `VERCEL_TOKEN` و `web/scripts/deploy-vercel.mjs` انجام می‌شود؛ CLI ورکل لازم نیست و استقرار با وضعیت `ERROR` اجرا را قرمز می‌کند.

```bash
python -m pip install -e .
npm --prefix web ci
npm --prefix web run build
```

## 🚫 حدود و ادعاهای نکرده

| ادعا نمی‌شود | چرا مهم است |
|---|---|
| ❌ امتیاز ترند بازدید را پیش‌بینی می‌کند | امتیاز از سیگنال‌های عمومی می‌گوید موضوع چقدر داغ است؛ پیش‌بینی دسترسی نیست. اطمینان کالیبراسیون زیر ۵ پست ثبت‌شده `low` می‌ماند و در اسنپ‌شات ارسال‌شده هیچ پستی ثبت نشده. |
| ❌ هر مسیر عمومی کامل است | بدون سشن، X و لینکدین و اینستاگرام فقط متن و شمارنده‌های عمومی می‌دهند؛ ایمپرشن، سِیو و دموگرافیک نیست، و اینستاگرام به یک آینهٔ عمومی RSSHub وابسته است. |
| ❌ خوشه‌بندی واژه‌ای کنایه را می‌فهمد | واژه‌های کم‌تکرار مشترک طنز، کنایه یا استعاره را نمی‌فهمند؛ ممکن است دو پستی که یک واژه را متفاوت به کار برده‌اند در یک خوشه بیفتند. |
| ❌ تلگرام گروه خصوصی یا جست‌وجوی سراسری یوتیوب | تلگرام فقط کانال‌های عمومی را می‌خواند؛ یوتیوب فقط آپلودهای کانال‌های تعریف‌شده را، و جست‌وجوی سراسری کلید Data API می‌خواهد. |
| ❌ همهٔ منابع همیشه بالا هستند | هر منبع یکی از چهار حالت `healthy`، `degraded`، `blocked` یا `empty` را گزارش می‌کند؛ وقتی تلگرام یا یوتیوب روی شبکه بلاک باشد دیجست می‌گوید، و پروکسی یا پل `translate.goog` لازم است. |
| ❌ مدل همهٔ ایده‌ها را می‌نویسد | بدون endpoint مدل، ایده‌ها از سازندهٔ محلی می‌آیند و `confidence: low` دارند؛ مدل بازنویس اختیاری است، نه شرط اجرای خط لوله. |
| ❌ اجرای زمان‌بندی‌شدهٔ گیت‌هاب تضمینی است | کرون گیت‌هاب best-effort است (اجرای ۰۴:۰۰ UTC در ۲۰۲۶-۱۲-۰۴ ساعت ۱۳:۵۱ UTC بالا آمد)؛ سه تلاش و `workflow_dispatch` هست، و `scripts/needs_run.py` تکرار را رد می‌کند. |
| ❌ API میزبان برای چند کاربر سخت‌شده است | این داشبورد شخصی است: نوشتن‌های بی‌توکن فقط same-origin و دارای سقف نرخ‌اند، اما سیستم حساب کاربری، جداسازی بین کاربران و ادعای ممیزی نفوذ مستقل وجود ندارد. |

## 🧪 تست‌ها

مجموعهٔ پایتون بدون شبکه است و ۲۷۱ تست دارد: ۲۶۹ تست خود پروژه به‌همراه ۲ تست قرارداد README (قرارداد هر متد `TestCase` در `tests/test_*.py` را می‌شمارد). تست‌های پروژه با pytest یا unittest اجرا می‌شوند، و CI همین مجموعه را روی هر پوش با پوشش، lint، فرمت، types، ممیزی وابستگی‌ها و ممیزی کنتراست CSS اجرا می‌کند.

```bash
python -m pytest -q
npm --prefix web test
```

اپ React ۱۵۹ تست vitest در ۱۶ فایل دارد که منطق خالص (استنادها، اسلات‌ها، عنوان‌ها، فکت‌ها، HTML امروز)، استیت‌استور و کامپوننت‌ها را می‌پوشاند. مجموعهٔ مرورگرش ۱۰ اعلان تست Playwright در ۳ فایل spec دارد (`npm --prefix web run e2e`): داک پنج‌تبی، کارت‌های زاویه با استناد، نقل‌قول و تاریخ روی کارت، پیش‌نویس استودیو، سلامت منابع در تنظیمات، لینک پرش با کیبورد، axe در سه عرض، ماندگاری رأی، پوستهٔ آفلاین و صفحهٔ ایستای امروز. بنر، کارت اجتماعی و کارت زنده با `palette/brand.py` از `palette/tokens.json` و `palette/project.json` ساخته می‌شوند.

جفت README با [`palette/contract.py`](palette/contract.py) و [`tests/test_readme.py`](tests/test_readme.py) به درخت کد لنگر است: نسخه باید با [`VERSION`](VERSION) یکی باشد، شمار تست باید با شمارش `tests/test_*.py` یکی باشد، سرفصل‌ها باید ترتیب توکن‌ها را نگه دارند، بلوک‌های bash دو صفحه باید یکی باشند، هر پیوند و دارایی نسبی باید وجود داشته باشد، عدد بج‌ها باید بخواند و واژه‌های ممنوع [`palette/tokens.json`](palette/tokens.json) رد می‌شوند. اجرای تنها با `python palette/contract.py --root .` خط `OK: 271 tests, version 0.2.0` را چاپ می‌کند. بعد از تغییر تگ‌لاین یا توکن:

```bash
python palette/tools/make_fonts.py --root .
python palette/brand.py --root .
```

### ساختار مخزن

```text
trendpilot/          CLI، کانفیگ، دیتابیس، کلاینت HTTP، مدل‌ها، پایپ‌لاین، enrich
trendpilot/collectors/  یک پلاگین برای هر منبع، به‌همراه صف سشن
trendpilot/engine/   موضوع‌ها، خوشه‌بندی، امتیاز ترند، ranker، ایده‌ها، LLM
trendpilot/delivery/ دیجست Markdown/JSON و فرمت تلگرام
trendpilot/api/      server.py و web/ (پوستهٔ PWA، گزارش، آیکون‌ها، فونت‌ها)
trendpilot/runner/   home runner برای منابع سشن‌دار
tests/               تست‌های پروژه و تست قرارداد README
scripts/             site_build، check_digest، needs_run، smoke_live، smoke_web،
                     uptime_check، watchdog_state، a11y_audit، make_icons، package
web/                 اپ React + Vite، اسپک‌های e2e، اسکریپت‌ها، اسنپ‌شات‌های public/data
palette/             توکن‌ها، صدای پروژه، فونت‌ها، رندرر برند و قرارداد Readme Palette
docs/brand/          banner.svg، banner-static.svg، social.svg، live.svg، about.svg و hero.jpg تولیدشده
examples/            digest-sample.md و digest-sample.json
deploy/              یونیت‌های systemd، اسکریپت نصب، اسکریپت‌های بررسی، کمک‌کنندهٔ تونل
.github/workflows/   ci.yml، daily.yml، web.yml، uptime.yml، watchdog.yml
config.example.toml  قالب کانفیگ مستندشده
VERSION              یک عدد نسخه برای بج‌ها، بنر و قرارداد
```

## ⭐ تاریخچهٔ ستاره

[![Star History Chart](https://api.star-history.com/svg?repos=mk18dev/trendpilot&type=Date)](https://star-history.com/#mk18dev/trendpilot&Date)

## 📄 مجوز

کد MIT است؛ [`LICENSE`](LICENSE) را ببین.

<p align="center">
  <img src="docs/brand/hero.jpg" alt="MK18.Dev">
</p>

<p align="center">
  📮 <a href="mailto:mk18.dev@gmail.com">mk18.dev@gmail.com</a> · 🧰 یکی از مخزن‌های MK18.Dev
</p>
