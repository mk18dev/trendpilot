# TrendPilot

رادار ترند روزانه برای کریتورها. هر روز از تلگرام، یوتیوب، ردیت، Hacker News، گوگل ترندز، گوگل نیوز و فیدهای RSS می‌خواند، موضوع‌های داغ را با شاهد و عدد رتبه‌بندی می‌کند، و برای هر موضوع چند ایده‌ی پست قابل انتشار می‌دهد: قلاب، زاویه، فرمت و دلیل انتخاب.

- وابستگی زمان اجرا: **صفر**. فقط کتابخانه‌ی استاندارد پایتون ۳.۱۱ یا بالاتر.
- دیتابیس: SQLite (WAL). سرور جدا لازم نیست.
- پلتفرم‌های نیازمند سشن (X، اینستاگرام، لینکدین) مسیر عمومی هم دارند؛ runner فقط برای متریک‌های خصوصی و فید کامل لازم است.
- بدون کلید هم کار می‌کند: ایده‌ها از موتور قالبی می‌آیند و برچسب `confidence: low` می‌خورند. با `llm.allow_anonymous = true` و یک endpoint سازگار با OpenAI، ایده‌ها از مدل می‌آیند و `medium` می‌شوند.

---

## شروع سریع (۳ دستور)

```
python -m trendpilot init
python -m trendpilot collect
python -m trendpilot digest --print
```

نمونه‌ی خروجی واقعی یک اجرا: `examples/digest-sample.md`.

تست‌ها (۶۳ تست، بدون وابستگی):

```
python -m pytest -q
```

سپس داشبورد:

```
python -m trendpilot serve
# http://127.0.0.1:8080
```

اجرای روزانه در ساعت مشخص:

```
python -m trendpilot scheduler --at 08:00
```

### نسخهٔ میزبانی‌شده (GitHub Pages)

هر روز ساعت ۰۴:۰۰ UTC (۰۷:۳۰ تهران) workflow در `.github/workflows/daily.yml` اجرا می‌شود: جمع‌آوری، ساخت دیجست، و ساختن سایت ایستا. آدرس ثابت:

```
https://mk18dev.github.io/trendpilot/
```

- دیتابیس بین اجراها با `actions/cache` می‌ماند تا پنجرهٔ ۷۲ ساعته‌ی موضوع‌ها خالی نشود.
- پیش از انتشار، `scripts/check_digest.py` دیجست را می‌سنجد: تاریخ امروز، حداقل ۵ موضوع، و انتخاب‌هایی که به موضوع موجود اشاره کنند. اگر جمع‌آوری نیمه‌کاره بماند، کار منتشر نمی‌شود.
- سلامت منبع فقط «پاسخ ۲۰۰» نیست: `fresh` و `newest_age_hours` هم می‌آید، و فیدی که تازه‌ترین پستش از ۴۸ ساعت قدیمی‌تر است در UI «کهنه» نشان داده می‌شود.
- مدل برای هر موضوع **یک درخواست جدا** می‌گیرد؛ قبلاً چهار موضوع در یک پاسخ می‌آمدند و اگر مدل شماره‌ها را جابه‌جا می‌کرد، ایده به موضوع اشتباه می‌چسبید.
- کش ترجمه با **متن** کلید می‌خورد، نه URL؛ ورودی‌های گوگل ترندز یک URL مشترک دارند و قبلاً همه یک ترجمه‌ی اشتباه می‌گرفتند.
- سایت ایستا با `python scripts/site_build.py _site` ساخته می‌شود: همان پوسته و همان شکل API، به‌صورت فایل. «ساخت متن» و «ترجمه» در مرورگر مستقیم به مدل keyless وصل می‌شوند.
- چون HTTPS است، از مرورگر گوشی «افزودن به صفحهٔ خانه» نصب واقعی PWA می‌دهد.
- بیلد دستی: Actions → daily → Run workflow.

برای دیدن کل مسیر بدون اینترنت:

```
python -m trendpilot demo
```

(داده‌ی دمو با `[SAMPLE DATA]` علامت‌گذاری شده و `meta.demo=true` دارد.)

---

## معماری

```
Collectors (plugin per source)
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
Feedback: python -m trendpilot feedback --idea-id 42 --platform x --impressions 12000 ...
```

### چرا خوشه‌بندی با واژه و نه embedding

مدل embedding محلی یعنی ۱۰۰ تا ۵۰۰ مگابایت دانلود و یک سؤال GPU. اشتراک واژه‌های کم‌تکرار در یک پنجره‌ی زمانی ضعیف‌تر است، اما قابل توضیح: هر خوشه دقیقاً می‌گوید با چه واژه‌هایی شکل گرفته. برای دیجستی که قرار است انسان به آن اعتماد کند، این مزیت بزرگ‌تری است.

### فرمول امتیاز ترند

```
velocity   = engagement_value / max(age_hours, 1)
baseline   = median(velocity) per platform over 7 days
lift       = 1 + velocity / baseline        # 1.0 یعنی «مثل همیشه»، هرگز صفر نمی‌شود
audience   = 0.6×max(platform_weights) + 0.4×میانگین(platform_weights)
score      = lift^0.6 × (1 + √platforms) × 0.5^(newest_age/18h) × (0.5 + niche) × audience × 25
```

سقف ۱۰۰. وزن هر پلتفرم در `[ranking.platform_weights]` قابل تغییر است: X و اینستاگرام و لینکدین بالای ۱، ردیت و گوگل‌نیوز پایین ۱. یعنی خوشه‌ای که از پلتفرمی می‌آید که خودت در آن منتشر می‌کنی، از خوشه‌ی خبری هم‌اندازه جلو می‌زند. `engagement_value` در `models.py` تعریف شده: views + 3×likes + 4×comments + 5×shares + votes.

**شفافیت عدد:** منابعی مثل RSS و گوگل‌نیوز عدد تعامل عمومی ندارند. برای آن‌ها `lift` روی ۱.۰ می‌ماند و دیجست به‌جای ضریب ساختگی، «پوشش خبری» و تعداد منبع را نشان می‌دهد. پس امتیاز بالا یعنی یا جهش تعامل واقعی، یا پوشش چندمنبعی؛ نه یک عدد از هوا.

### کالیبراسیون با بازخورد واقعی

هر ایده در دیجست یک شناسه دارد (`#42`). بعد از انتشار، همان شناسه را با ایمپرشن ثبت کن:

```bash
python -m trendpilot feedback --idea-id 42 --platform x --impressions 12000 --likes 240
```

`ranker.py` بعد از هر اجرا نسبت عملکرد هر پلتفرم و هر فرمت را به میانه‌ی کل می‌سنجد:

- زیر ۵ پست: هیچ ضریبی اعمال نمی‌شود و اطمینان `low` می‌ماند.
- ۵ پست: گروه‌هایی که حداقل ۲ نمونه دارند ضریب می‌گیرند و اطمینان `medium` می‌شود.
- ۲۰ پست: اگر هم پلتفرم و هم فرمت شاهد داشته باشند، اطمینان `high` می‌شود.
- ضریب هر گروه بین ۰.۷ و ۱.۵ محدود است و با ۵ نمونه‌ی ساختگی به میانه کشیده می‌شود؛ یک پست تنها هیچ‌وقت امتیاز را جابه‌جا نمی‌کند.
- اگر ایمپرشن مخفی باشد، از لایک/کامنت/شیر (۲۰/۵۰/۸۰) سیگنال تقریبی ساخته می‌شود.

### شاهد بدون تکرار

وقتی شش رسانه یک خبر را پوشش می‌دهند، دیجست یک شاهد نشان می‌دهد نه شش نسخه. دو تیتر یک روایت حساب می‌شوند اگر واژه‌هایشان هم‌پوشانی بالا داشته باشد، یا یک واژه‌ی کم‌تکرار مشترک (مثل `sabotage`) به‌همراه یک واژه‌ی مشترک دیگر داشته باشند. شاهدها هم باید حداقل دو واژه از سه واژه‌ی اصلی موضوع را داشته باشند؛ خبر بی‌ربط وارد بخش شاهد نمی‌شود.

---

## پیکربندی

`config.toml` را از `config.example.toml` کپی کن (یا `init` اجرا کن). مهم‌ترین بخش‌ها:

| کلید | معنی |
|---|---|
| `app.output_language` | `fa` یا `en` برای قلاب‌ها و متن دیجست |
| `app.calendar` | `jalali` (پیش‌فرض) تاریخ شمسی در تلگرام و داشبورد؛ `gregorian` تاریخ ISO |
| `app.niche_exploration` | سهم موضوع‌های خارج از حوزه‌های تعریف‌شده (پیش‌فرض ۰.۱۵) |
| `niches` | وزن هر حوزه؛ با تغییر این جدول محتوایت از AI engineering فراتر می‌رود، بدون دست زدن به کد |
| `collectors.*.enabled` | روشن/خاموش کردن هر منبع |
| `collectors.x_public.accounts` | حساب‌های X که بدون سشن خوانده می‌شوند |
| `collectors.linkedin_public.people` | پروفایل‌های لینکدین برای مسیر عمومی |
| `collectors.instagram_public.accounts` | حساب‌های اینستاگرام که از آینه‌ی RSSHub خوانده می‌شوند |
| `collectors.instagram_public.rsshub` | آدرس آینه‌های RSSHub (به‌ترتیب امتحان می‌شوند) |
| `collectors.instagram_public.topics` | موضوع‌هایی که برای یافتن لینک پست اینستاگرام جست‌وجو می‌شوند |
| `digest.topics` | تعداد موضوع در خروجی |
| `digest.exploration_slots` | چند موضوع خارج از حوزه اجازه‌ی ورود به دیجست دارند (پیش‌فرض ۱) |
| `ranking.platform_weights` | وزن هر پلتفرم در امتیاز؛ بالای ۱ برای پلتفرم‌هایی که خودت در آن‌ها منتشر می‌کنی |
| `llm.enabled` | روشن کردن بازنویسی قلاب با مدل |
| `network.proxy` | پروکسی خروجی وقتی شبکه‌ات تلگرام/یوتیوب/ردیت را بلاک می‌کند |
| `delivery.telegram.enabled` | ارسال دیجست به تلگرام |
| `delivery.telegram.proxy` | پروکسی مخصوص ارسال (اگر خالی باشد از `network.proxy` استفاده می‌شود). پروکسی `socks5h://` از طریق `curl` ارسال می‌شود |

کلیدها از محیط هم خوانده می‌شوند: `TELEGRAM_BOT_TOKEN`، `TELEGRAM_CHAT_ID`، `TELEGRAM_PROXY`، `OPENAI_API_KEY` یا `OPENROUTER_API_KEY`، `TRENDPILOT_TOKEN`.

ارسال دستی: `python -m trendpilot digest --send`. ربات باید در کانال/گروه ادمین باشد؛ `chat_id` می‌تواند `@username` یا شناسه‌ی عددی باشد. تسک روزانه‌ی ویندوز از `deploy/daily.cmd` استفاده می‌کند که collect و سپس `digest --send` را اجرا می‌کند.

قالب تلگرام جدا از فایل Markdown است (`trendpilot/delivery/telegram_format.py`): یک پیام HTML با تیتر ایموجی‌دار، سه انتخاب با قلاب، و برای هر موضوع یک خط امتیاز، یک قلاب و لینک کوتاه منبع. کل دیجست در یک پیام جا می‌شود (سقف ۳۶۰۰ نویسه) و هیچ بلوکی وسط دو پیام نمی‌شکند. برای لینک داشبورد، `delivery.telegram.dashboard_url` را ست کن.

### زبان خروجی

`output_language = "fa"` قلاب‌های فارسی می‌دهد. `"en"` انگلیسی. خودِ تحلیل (امتیاز، شاهد، پلتفرم) مستقل از زبان است.

---

## منابع و واقعیت هر کدام

| منبع | روش | کلید لازم | از IP دیتاسنتر | وقتی شبکه بلاک است |
|---|---|---|---|---|
| Telegram | `t.me/s/<channel>` | خیر | معمولاً کار می‌کند | پل `translate.goog` |
| YouTube | RSS کانال، بعد HTML کانال (`ytInitialData`) | خیر | بله | پل + پارس HTML |
| Reddit | JSON عمومی، بعد Arctic Shift | خیر | بله (با UA مناسب) | Arctic Shift (آینه‌ی عمومی) |
| Hacker News | Firebase API، با fallback به RSS | خیر | بله | RSS |
| GitHub | Search API | اختیاری (توکن برای سقف بالاتر) | بله | — |
| Google Trends | RSS روزانه | خیر | بله | — |
| Google News | RSS جست‌وجو | خیر | بله | — |
| RSS | هر فید | خیر | بله | — |
| X (عمومی) | پروفایلِ مهمان؛ microdata داخل `<article>` | خیر | از پل | پل `translate.goog` |
| LinkedIn (عمومی) | JSON-LD پروفایل | خیر | بله | — |
| Instagram (عمومی) | RSSHub عمومی + oEmbed | خیر | بله | آینه‌ی RSSHub |
| X (سشن) | مرورگر + runner | کوکی سشن | **خیر** | سشن لازم است |
| Instagram (سشن) | مرورگر + runner | کوکی سشن | **خیر** | سشن لازم است |
| LinkedIn (سشن) | مرورگر + runner | کوکی سشن | **خیر** | سشن لازم است |

`needs_session = True` یعنی collector فقط job در صف می‌گذارد؛ خودش هیچ صفحه‌ای نمی‌خواند.

### مسیر عمومی: سه پلتفرم بدون هیچ سشن

صفحه‌ای که به یک بازدیدکننده‌ی ناشناس نشان داده می‌شود، همان چیزی است که می‌شود خواند؛ و کافی است:

| پلتفرم | چه چیزی واقعاً می‌آید | چه چیزی نمی‌آید |
|---|---|---|
| X | متن پست، زمان دقیق، ویو، لایک، ریپلای، ریپست، نمایش نام نویسنده | ایمپرشن، سِیو، دموگرافیک مخاطب |
| LinkedIn | تیتر نوشته‌ی بلند، تاریخ انتشار، تعداد لایک | بازدید، کامنت به‌تفکیک، ایمپرشن |
| Instagram | کپشن کامل، لینک پست و تاریخ انتشار (RSSHub)؛ تأیید با oEmbed | لایک، سِیو، بازدید، ایمپرشن |

X هر پروفایل را برای مهمان با microdata می‌سازد (`itemid="https://x.com/<user>/status/<id>"`)؛ همان بلوک، `interactionStatistic` را هم دارد، پس تعداد لایک و ریپست عدد واقعی است نه تخمین. شمارنده‌ی فالوور نویسنده هم در همان مقاله است و با `interactionType` از تعامل پست جدا می‌شود. در اجرای واقعی، پنج حساب (`sama`, `karpathy`, `simonw`, `_akhaliq`, `omarsar0`) ۵۸ پست ۲۱ روز اخیر دادند.

LinkedIn هر پروفایل یک گراف JSON-LD دارد که نودهای `Article` آن نوشته‌های خودِ فرد است: تیتر، `datePublished` و `LikeAction`. سه پروفایل، ۱۸ نوشته دادند — یک درخواست برای هر نفر.

Instagram سخت‌ترین بود: به این شبکه وصل نمی‌شود، به پروکسی گوگل `400/429` می‌دهد و viewerهای عمومی (`imginn`, `pixnob`, `gramhir`, `snapinsta`, `dumpor`) با `403/429` یا پوسته‌ی جاوااسکریپت جواب می‌دهند. درِ باز، یک آینه‌ی عمومی RSSHub است که پروفایل را به RSS تبدیل می‌کند: کپشن کامل، لینک پست و تاریخ انتشار، یک درخواست برای هر حساب. اجرای واقعی: `openai` ۸ کپشن و `nvidia` ۷ کپشن در ۶ ثانیه، و دو لینک نمونه با `oEmbed` مستقل تأیید شد (`author_name = openai`). `deepmind` آن لحظه `503` داد و منبع `degraded` شد — آینه کش خودش را گرم می‌کند، برای همین یک بار retry می‌شود. اگر آینه در دسترس نباشد، مسیر دوم همان `oEmbed` روی لینک‌های `instagram.com/p/...` پیداشده در کورپس است و در آخر viewer. لایک و بازدید از هیچ‌کدام نمی‌آید.

### پل `translate.goog` چیست

اگر `t.me` یا `youtube.com` از شبکه‌ات بلاک باشد، درخواست به‌صورت خودکار از خواننده‌ی
`*.translate.goog` گوگل رد می‌شود (`https://t-me.translate.goog/s/durov?...`). نه کلید
می‌خواهد نه حساب؛ همان صفحه را گوگل می‌آورد و ما پارس می‌کنیم. با
`network.bridge = false` خاموش می‌شود و با `network.bridge = true` (پیش‌فرض) روشن است.
هر میزبان که یک بار رد کند، ۳۰ دقیقه مستقیم امتحان نمی‌شود تا اجرا کند نشود.

### وضعیت منابع چهار حالت دارد

| وضعیت | معنی |
|---|---|
| `healthy` | داده آمد، بدون خطا |
| `degraded` | داده آمد ولی بعضی هدف‌ها خطا دادند |
| `blocked` | هیچ داده‌ای نیامد (شبکه، کپچا، بلاک) |
| `empty` | درخواست موفق بود ولی پستی برنگشت |

اگر شبکه‌ات `t.me` یا `youtube.com` را بلاک کند، منبع `blocked` می‌شود و بقیه‌ی سیستم ادامه می‌دهد؛ دیجست همان روز این را صریح نشان می‌دهد. در آن حالت یا روی VPS اجرا کن، یا در `[network]` یک پروکسی بگذار.

سه منبع رایج، مسیر دوم آماده دارند و بدون هیچ کلیدی دوباره سبز می‌شوند:

| منبع | مسیر دوم | چرا کار می‌کند |
|---|---|---|
| Telegram | `t-me.translate.goog/s/<channel>` | گوگل صفحه را می‌آورد؛ ویجت‌های بازدید/تاریخ دست‌نخورده‌اند |
| YouTube | صفحه‌ی کانال از پل، پارس `ytInitialData` | RSS از پل HTML می‌شود؛ عنوان، بازدید و سن ویدیو از `lockupViewModel` می‌آید |
| Reddit | `arctic-shift.photon-reddit.com` | آینه‌ی عمومی ردیت است، کلید نمی‌خواهد |
| X | صفحه‌ی پروفایل مهمان، مایکرو‌دیتای schema.org | متن، تاریخ و شمارنده‌های تعامل در همان HTML هستند |
| LinkedIn | JSON-LD گراف پروفایل | پست‌های بلند، تاریخ و لایک در `Article`ها |
| Instagram | آینه‌ی عمومی RSSHub | کپشن کامل، permalink و تاریخ انتشار؛ یک درخواست برای هر پروفایل |

ردیت در حالت مهمان روی خیلی از شبکه‌ها چالش جاوااسکریپت می‌دهد و `old.reddit` از پل به صفحه‌ی ورود می‌رسد؛ به همین دلیل مسیر دومش آینه است، نه HTML. اینستاگرام هم صفحه‌ی پروفایل را به `/accounts/login/` می‌فرستد و صفحه‌ی پست را با 429؛ به همین دلیل آینه انتخاب شد.

اگر مسیر دوم هم با `429` جواب بدهد، منبع `degraded` علامت می‌خورد نه `blocked`: یک دقیقه صبر کافی است و دیجست همین را می‌گوید.

---

## Home runner

روی کامپیوتری که IP خانگی دارد:

```
pip install playwright
playwright install chromium
python -m trendpilot runner --login x          # یک بار وارد شو
python -m trendpilot runner --server http://VPS:8080 --token XXX
```

پروفایل مرورگر در `data/runner-profile` می‌ماند، پس ورود تکرار نمی‌شود. اگر runner خاموش باشد، فقط همان سه منبع دیرتر به‌روز می‌شوند؛ بقیه‌ی سیستم کار می‌کند.

---

## استقرار روی VPS

```
git clone <repo> && cd trendpilot
cp config.example.toml config.toml
docker compose up -d --build
```

دو سرویس: `api` (داشبورد و API) و `scheduler` (اجرای روزانه). دیتابیس در `./data` است.

بدون داکر:

```
python -m trendpilot serve --host 0.0.0.0 --port 8080   # با systemd
python -m trendpilot scheduler --at 08:00
```

برای دسترسی از بیرون، پشت reverse proxy با TLS بگذار و `server.token` را پر کن؛ نوشتن‌ها بدون توکن باز می‌مانند.

### پنجره‌ی عمومی بدون سرور (Cloudflare quick tunnel)

اگر نه VPS داری نه دامنه، همان ماشین با یک تونل خروجی عمومی می‌شود؛ بدون حساب، بدون کلید، با TLS:

```powershell
python -m trendpilot serve --port 8080          # ترمینال ۱
.\deploy\tunnel\start-tunnel.ps1                # ترمینال ۲  → https://<random>.trycloudflare.com
```

`cloudflared.exe` (ویندوز، amd64) در `deploy/tunnel/` است؛ روی لینوکس:
`curl -L https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64 -o cloudflared && chmod +x cloudflared && ./cloudflared tunnel --protocol http2 --url http://127.0.0.1:8080`.

در همین ماشین تست شد: `GET /`، `/api/health` و `/api/digest` از اینترنت `200` دادند و `POST`ها همچنان توکن می‌خواهند. دو محدودیت را بدان: آدرس در هر ری‌استارت عوض می‌شود، و ماشین باید روشن بماند. برای آدرس ثابت، یک named tunnel با حساب رایگان Cloudflare بزن.

### اپ موبایل (PWA)

همان سرور، در `/` یک اپ نصب‌شدنی می‌دهد: صفحه‌ی موبایل‌محور با پنج تب «امروز / زاویه‌ها / منابع / استودیو / تنظیمات»، نوار پایین پنج‌گانه‌ی شیشه‌ای، تم روز و شب، کش آفلاین و آیکون اختصاصی. فایل‌ها در `trendpilot/api/web/` هستند (بدون build step، بدون Node).

- **امروز:** انتخاب اول به‌صورت کارت شاخص با گیج امتیاز و برچسب اطمینان، دو انتخاب دیگر به‌صورت ریل افقی، آمار روز و فهرست موضوع‌های داغ با تعداد پست و منبع.
- **زاویه‌ها:** هر موضوع با سه زاویه (تحلیلی، عملی، روایی)؛ انتخاب زاویه همان را به استودیو می‌برد.
- **منابع:** یازده منبع گروه‌بندی‌شده (شبکه‌ها، انجمن‌ها، فنی، خبری) با وضعیت سالم/قدیمی/مسدود؛ هر منبع یک صفحه‌ی پست‌ها با ترجمه‌ی فارسی و دکمه‌ی «ساخت متن».
- **استودیو:** منبع، زاویه، پلتفرم مقصد، لحن و طول را انتخاب می‌کنی و متن بومی همان پلتفرم ساخته می‌شود. اول یک داربست فوری نشان داده می‌شود، بعد متن مدل جای آن می‌نشیند؛ برچسب `DRAFT` و `MODEL` می‌گوید کدام است. شمارنده‌ی نویسه و سقف هر پلتفرم (X، لینکدین، تلگرام، اینستاگرام) همان‌جا دیده می‌شود و دکمه‌ی کپی دارد.
- **تنظیمات:** وضعیت منابع، تاریخ آخرین اجرا، فعال بودن مدل، انتخاب تم، و راهنمای نصب.

- **نصب:** در اندروید دکمه‌ی «نصب اپ روی گوشی» یا منوی مرورگر؛ در آیفون از دکمه‌ی اشتراک‌گذاری، «Add to Home Screen». نصب و کش آفلاین فقط روی HTTPS یا `localhost` فعال می‌شود، چون Service Worker در HTTP معمولی ثبت نمی‌شود.
- **آزمایش در همان Wi-Fi:** `python -m trendpilot serve --host 0.0.0.0 --port 8080` آدرس `http://<lan-ip>:8080` را چاپ می‌کند؛ گوشی همان را در مرورگر باز می‌کند (بدون نصب، ولی کامل کار می‌کند).
- **نصب واقعی روی گوشی:** خروجی تونل HTTPS بالا را در گوشی باز کن و نصب کن. برای آدرس ثابت، VPS یا named tunnel لازم است.
- **از گوشی چه می‌شود کرد:** خواندن دیجست، کپی قلاب، پر کردن فرم «ثبت بازدید» و «اجرای دستی». این دو مورد آخر `server.token` می‌خواهند و توکن فقط در `localStorage` همان گوشی می‌ماند.
- **آفلاین:** پوسته توسط `sw.js` و آخرین دیجست توسط `app.js` کش می‌شود؛ وقتی سرور در دسترس نباشد همان نسخه با برچسب «آفلاین» نشان داده می‌شود.
- **آیکون‌ها:** `python scripts/make_icons.py` (فقط استاندارد پایتون، بدون Pillow).

نوتیفیکیشن پوش وجود ندارد؛ برای یادآور روزانه همان پیام تلگرام است.

**ساخت متن از اپ:** دکمه‌ی «ساخت متن» در هر پست یا زاویه، `POST /api/compose` را صدا می‌زند. این مسیر توکن اپراتور نمی‌خواهد ولی فقط از همان مبدأ پذیرفته می‌شود (`Origin` باید با `Host` یکی باشد)، چون فقط سهمیه‌ی مدل را خرج می‌کند و داده‌ای را تغییر نمی‌دهد. اگر مدل در دسترس نباشد، همان داربست محلی برمی‌گردد و برچسب `DRAFT` می‌ماند.

### اجرای روزانه روی ویندوز (بدون سرور)

اگر سرور نداری، همان ماشین خودت کافی است:

```powershell
python -m trendpilot collect
python -m trendpilot digest
```

و برای خودکار شدن، یک Scheduled Task روزانه (اینجا ۰۸:۰۰):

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

---

## امنیت

- توکن سرور فقط در هدر `Authorization` پذیرفته می‌شود.
- کوکی سشن هیچ‌وقت به سرور فرستاده نمی‌شود؛ فقط پروفایل مرورگر روی ماشین خودت است.
- خروجی `evidence` لینک است، نه HTML تزریقی؛ داشبورد با `textContent` می‌نویسد.
- توکن ربات تلگرام در فایل کانفیگ یا محیط، نه در دیتابیس.

---

## محدودیت‌های صادقانه

1. **پیش‌بینی ویو وجود ندارد.** امتیاز ترند، داغی موضوع را می‌سنجد؛ تضمین بازدید نیست. کالیبراسیون با بازخورد پست‌های خودت انجام می‌شود، اما تا وقتی داده‌ای ثبت نشود اطمینان `low` است و ضریبی اعمال نمی‌شود.
2. X، لینکدین و اینستاگرام بدون سشن هم خوانده می‌شوند (X و لینکدین با اعداد واقعی تعامل؛ اینستاگرام از آینه‌ی RSSHub با کپشن و تاریخ). بازدید و ایمپرشن هیچ‌کدام بدون سشن نمی‌آید.
3. اینستاگرام بدون سشن به یک آینه‌ی عمومی RSSHub وابسته است: لایک و بازدید آن هرگز نمی‌آید، و اگر آینه خودش را گرم نکند یک حساب در آن اجرا جا می‌افتد (`deepmind` در اجرای آخر `503` داد).
4. خوشه‌بندی واژه‌محور، طنز و کنایه را نمی‌فهمد.
5. تلگرام فقط کانال عمومی؛ گروه‌های خصوصی خوانده نمی‌شوند.
6. یوتیوب فقط آپلودهای کانال‌های تعریف‌شده؛ جست‌وجوی سراسری نیاز به کلید Data API دارد.

---

## معیار کیفیت هر بخش (چک‌لیست ۹.۵)

| بخش | معیار پذیرش | وضعیت |
|---|---|---|
| Collector contract | افزودن منبع = یک کلاس + یک خط ثبت؛ خرابی یک منبع بقیه را نمی‌خواباند | ✅ تست‌شده |
| Telegram | پارس متن/تاریخ/بازدید از صفحه‌ی عمومی | ✅ اجرای واقعی: ۵۴ پست از ۳ کانال |
| YouTube | RSS، و پارس HTML کانال وقتی RSS بسته است | ✅ اجرای واقعی: ۶۰ ویدیو |
| Reddit | JSON، و آینه‌ی Arctic Shift وقتی JSON چالش می‌دهد | ✅ اجرای واقعی: ۱۲۵ پست |
| HN | Firebase API با fallback RSS | ✅ اجرای واقعی |
| GitHub | سرچ مخزن با ستاره، توکن اختیاری | ✅ اجرای واقعی |
| Trends / News / RSS | پارس تاریخ، ترافیک، حذف نام ناشر از تیتر | ✅ اجرای واقعی |
| شبکه‌ی بسته | پل خودکار برای میزبان‌های بلاک‌شده، بدون کلید | ✅ ۲ تست + اجرای واقعی |
| X (بدون سشن) | پروفایل مهمان: متن، تاریخ، ویو، لایک، ریپلای، ریپست | ✅ اجرای واقعی: ۵۸ پست از ۵ حساب |
| LinkedIn (بدون سشن) | گراف JSON-LD: تیتر، تاریخ، لایک | ✅ اجرای واقعی: ۱۸ نوشته از ۳ پروفایل |
| Instagram (بدون سشن) | RSSHub عمومی: کپشن، لینک، تاریخ؛ با fallback به oEmbed و viewer | ✅ اجرای واقعی: ۱۵ کپشن از ۲ حساب، تأیید با oEmbed |
| Clustering | بدون زنجیره‌شدن، پیوند فقط با هسته‌ی مشترک، حذف بازنشر | ✅ ۷ تست |
| Trend score | ترند داغ > ترند سرد، بازه‌ی ۰ تا ۱۰۰، lift شفاف | ✅ ۲ تست |
| Feedback ranker | فقط با ۲+ نمونه جابه‌جا می‌شود، تک‌پست بی‌اثر، سقف ضریب | ✅ ۳ تست |
| Ideas | هر موضوع ایده دارد، دو پلتفرم مختلف، خروجی برای یک روز پایدار | ✅ ۲ تست |
| Digest | Markdown با شاهد و لینک، شناسه‌ی ایده، chunking امن تلگرام | ✅ ۲ تست |
| Storage | dedupe، به‌روزرسانی متن و engagement | ✅ تست |
| Config | اجرا بدون فایل کانفیگ | ✅ تست |
| Dashboard / API | health، digest، job queue، feedback | ✅ smoke test |
| Lint / types / CI | `ruff check`، `ruff format --check`، `mypy`، اجرای تست در CI | ✅ تمیز + workflow

---

## ساختار پروژه

```
trendpilot/
├── trendpilot/
│   ├── config.py  db.py  http.py  models.py  util.py  pipeline.py  cli.py
│   ├── collectors/  base.py feeds.py telegram_web.py youtube.py reddit.py
│   │                hackernews.py social_public.py session.py __init__.py
│   ├── engine/      topics.py cluster.py trend.py ideas.py llm.py ranker.py
│   ├── delivery/    digest.py telegram.py
│   ├── api/         server.py  web/ (index.html، app.js، style.css، sw.js، fonts، icons)
│   └── runner/      home_runner.py
├── tests/           test_core.py
├── scripts/         site_build.py (نسخهٔ ایستا)  package.py (زیپ تحویل)
├── config.example.toml  pyproject.toml
├── deploy/  (systemd, install.sh, check.ps1/sh)
├── .github/workflows/  ci.yml  daily.yml (Pages)
├── Dockerfile  docker-compose.yml
└── data/  (ساخته می‌شود، در گیت نیست)
```

---

## دستورهای API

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
| GET | `/api/jobs/next?platform=x` | job بعدی برای runner |
| POST | `/api/jobs/<id>/result` | ثبت نتیجه‌ی runner |
| POST | `/api/jobs/<id>/fail` | ثبت خطای runner |
| POST | `/api/run` | اجرای کامل (نیاز به توکن) |
| POST | `/api/feedback` | ثبت ایمپرشن پست واقعی (نیاز به توکن) |

در نسخهٔ ایستا همین مسیرها فایل‌اند (`api/digest`، `api/feeds`، `api/feed/<key>`، `api/content`، `api/health`)، و `api/compose`/`api/translate` وجود ندارند؛ اپ خودش در مرورگر به مدل وصل می‌شود.

---

## مسیر توسعه

- کالیبراسیون پیشرفته‌تر (رگرسیون روی ساعت انتشار و طول متن، بعد از ۵۰ پست)
- اتصال مستقیم به زمان‌بندی انتشار
- گزارش هفتگی روند عملکرد
- پشتیبانی MTProto برای کانال‌های خصوصی تلگرام
