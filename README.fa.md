<p align="center"><a href="README.md">English</a> | <b>فارسی</b></p>

<div dir="rtl">

# SurfaceX

**پایش کم‌ریسک سطح حمله برای برنامه‌های امنیتی مجاز.**

[![Demo](https://img.shields.io/badge/demo-live-brightgreen)](https://surfacex-alpha.vercel.app/)
[![Status](https://img.shields.io/badge/status-active%20development-blue)]()
[![License](https://img.shields.io/badge/license-TBD-lightgrey)]()

SurfaceX ردپای خارجی یک هدف را کشف و پیگیری می‌کند — ساب‌دامین‌ها، رکوردهای DNS، سرویس‌های زنده، گواهی‌های TLS، پورت‌های باز و تغییرات در طول زمان — و در عین حال داخل محدوده می‌ماند و اثر را تا حد امکان کم نگه می‌دارد.

> اسکن‌ها داخل محدوده می‌مانند. مراحل اختیاری هستند. نتایج در طول زمان پیگیری می‌شوند.

**دموی زنده:** [surfacex-alpha.vercel.app](https://surfacex-alpha.vercel.app/)

---

## چرا SurfaceX

بیشتر ابزارهای شناسایی سریع و پرنویز هستند. SurfaceX نقطه مقابل آن است: کنترل‌شده، قابل حسابرسی و ساخته‌شده برای برنامه‌هایی که به محدوده و اثر اهمیت می‌دهند.

| اصل | معنی |
| --- | --- |
| **محدوده اول** | هر نتیجه با محدوده برنامه بررسی می‌شود. هیچ چیز بیرون از آن ذخیره یا اسکن نمی‌شود. |
| **اثر کم** | نرخ کند، timeout کوتاه و پورت‌های حداقلی به‌صورت پیش‌فرض. |
| **مراحل اختیاری** | به‌صورت پیش‌فرض غیرفعال؛ مراحل فعال نیاز به تأیید صریح دارند. |
| **پیگیری تغییرات** | روی چیزهای جدید از آخرین اسکن تمرکز کنید، نه فهرست بلند همه چیز. |
| **قابل حسابرسی** | هر اسکن ثبت می‌کند چه کسی آن را شروع کرده، روی چه هدفی، با کدام مراحل و چه زمانی. |

---

## امکانات

| مرحله | توضیح | هدف را لمس می‌کند؟ |
| --- | --- | --- |
| **ساب‌دامین‌ها** | کشف غیرفعال از طریق subdomain.center، Anubis، HackerTarget، Cert Spotter، Wayback، subfinder، crt.sh و Chaos/VirusTotal اختیاری | خیر، فقط منابع شخص ثالث |
| **DNS** | حل A/AAAA/CNAME با `dnsx` | فقط سرورهای DNS |
| **بررسی HTTP** | وضعیت، عنوان، تکنولوژی، فاوآیکون، هدرها، URL نهایی و گواهی TLS (`httpx`) | بله — با نرخ محدود روی پورت‌های 80/443 |
| **پورت‌ها** | اسکن connect با `naabu` روی IPهای حل‌شده (پیش‌فرض top-100؛ top-1000 یا محدوده کامل با انتخاب صریح؛ IPهای CDN فقط محدود به 80/443) | بله — تأیید دوگانه (مجوز هر برنامه + `PORTS_ENABLED` ورکر) |

قابلیت‌های بیشتر:

- جستجوی سبک Shodan (`tech:`، `port:`، `status:`، `title:`، `domain:`، `new:7d`، `cdn:false`، …)
- خروجی CSV
- پیگیری گواهی TLS + بازخورد SANهای داخل محدوده
- رویدادهای تغییر با baseline آرام در اولین اجرا

> **برنامه‌ریزی‌شده:** بررسی‌های اختیاری آسیب‌پذیری (Nuclei با قالب‌های امن) در نقشه راه است و هنوز جمع‌آوری نمی‌شود. [`ROADMAP.md`](ROADMAP.md) را ببینید.

---

## معماری

```
┌────────────┐      ┌────────────┐      ┌────────────┐
│ Dashboard  │ ───▶ │    API     │ ◀─── │   Worker   │
│  Next.js   │      │  FastAPI   │      │   Python   │
└────────────┘      └─────┬──────┘      └────────────┘
                          │
                    ┌─────▼──────┐
                    │  Postgres  │
                    └────────────┘
```

- **داشبورد** — برنامه‌ها، کارها، نتایج و جستجو.
- **API** — منبع واحد حقیقت: احراز هویت، اعتبارسنجی، بررسی محدوده، حذف تکراری‌ها، ذخیره‌سازی و صف کارها.
- **Worker** — روی دستگاه *شما* اجرا می‌شود؛ فقط از طریق HTTPS خروجی API را poll می‌کند (بدون پورت باز، بدون اعتبارنامه دیتابیس).

اجزا فقط از طریق قرارداد API با هم صحبت می‌کنند، بنابراین هر کدام می‌تواند مستقل میزبانی، جایگزین یا بازنویسی شود.

---

## پشته فناوری

| لایه | فناوری |
| --- | --- |
| داشبورد | Next.js · TypeScript · Tailwind CSS · shadcn/ui |
| API | FastAPI (Python 3.12) |
| دیتابیس | PostgreSQL (+ `JSONB` برای خروجی خام ابزارها) |
| Worker | Python · ابزارهای ProjectDiscovery (`dnsx`، `httpx`، `naabu`، `subfinder` اختیاری) |

---

## شروع سریع

**پیش‌نیازها:** Python 3.12، [uv](https://docs.astral.sh/uv/)، [Bun](https://bun.sh/) (یا Node.js)، و PostgreSQL (محلی یا میزبانی‌شده).

```bash
# 1. API
cd api
uv venv --python 3.12
uv pip install -r requirements.txt
cp .env.example .env        # تنظیم DATABASE_URL و WORKER_TOKEN
uv run python db/migrate.py # ساخت/به‌روزرسانی اسکیمای دیتابیس
uv run uvicorn main:app --reload

# 2. Worker
cd worker
uv venv --python 3.12
uv pip install -r requirements.txt
cp .env.example .env        # تنظیم API_URL و WORKER_TOKEN (همان توکن API)
uv run main.py              # poll دائمی (یا: uv run main.py --once)

# 3. داشبورد
cd dashboard
bun install
bun run dev
```

[http://localhost:3000](http://localhost:3000) را باز کنید.

> داشبورد در حال حاضر به‌صورت خودکفا با داده‌های دموی همراه اجرا می‌شود و برای توسعه محلی به هیچ متغیر محیطی نیاز ندارد. میزبانی کامل و اتصال بک‌اند (Render + Vercel + Neon + worker روی کامپیوتر شما) در [`DEPLOY.md`](DEPLOY.md) توضیح داده شده است.

---

## ساختار پروژه

```
surfacex/
├── api/                   # بک‌اند FastAPI
├── worker/                # worker اسکنر (منابع + مراحل)
├── dashboard/             # فرانت‌اند Next.js (atomic design + shadcn/ui)
├── design/                # مراجع طراحی صفحه فرود
├── ARCHITECTURE.md        # طراحی سیستم، مراحل، مدل داده
├── DEPLOY.md              # راهنمای استقرار در محیط عملیاتی
├── ROADMAP.md             # کارهای برنامه‌ریزی‌شده
├── docker-compose.yml     # Postgres محلی اختیاری
└── render.yaml            # blueprint رندر برای API
```

---

## مدل ایمنی

- **اول غیرفعال** — منابع ساب‌دامین هرگز با هدف تماس نمی‌گیرند.
- **تأیید دوگانه برای پورت‌ها** — هم تنظیم برنامه و هم فلگ `PORTS_ENABLED` ورکر باید فعال باشند.
- **اجرای محدوده در API** — نتایج خارج از محدوده حذف می‌شوند.
- **ریدایرکت‌ها روی همان هاست می‌مانند** — `Location` خارج از هاست به‌عنوان URL نهایی ثبت می‌شود اما هرگز درخواست نمی‌شود، بنابراین اسکن نمی‌تواند از طریق ریدایرکت از محدوده خارج شود.
- **بررسی کم‌اثر** — نرخ‌ها و timeoutهای محافظه‌کارانه به‌صورت پیش‌فرض؛ بررسی HTTP فقط پورت‌های 80/443.
- **ورکر متعلق به شماست** — اسکن فعال از دستگاهی که کنترل می‌کنید اجرا می‌شود، هرگز از CI، sandbox مشترک یا دموی عمومی.
- **بدون راز در مرورگر** — مرورگر هرگز توکن ورکر یا URL دیتابیس را نمی‌بیند.

---

## نقشه راه

**اکنون موجود:** کشف غیرفعال ساب‌دامین، حل DNS، بررسی HTTP همراه با اطلاعات TLS، اسکن پورت، پیگیری تغییرات، جستجو و خروجی CSV.

**برنامه‌ریزی‌شده:** بررسی‌های اختیاری آسیب‌پذیری (Nuclei)، brute force DNS با فیلتر wildcard، هشدارهای Telegram، اسکن‌های زمان‌بندی‌شده و ایمپورت c99.

برای جزئیات [`ROADMAP.md`](ROADMAP.md) و [`ARCHITECTURE.md`](ARCHITECTURE.md) را ببینید.

---

## مستندات

- [`ARCHITECTURE.md`](ARCHITECTURE.md) — طراحی سیستم، مدل مراحل، جریان داده، قراردادهای فرانت‌اند
- [`DEPLOY.md`](DEPLOY.md) — استقرار Render + Vercel + Neon، راه‌اندازی worker، نکات امنیتی
- [`ROADMAP.md`](ROADMAP.md) — ترتیب کارها و مراحل برنامه‌ریزی‌شده

<details>
<summary><strong>جزئیات مرجع</strong> (منابع worker، رفتار مراحل، سینتکس جستجو، پیکربندی)</summary>

### منابع Worker

worker نه ماژول منبع دارد. ترتیب اجرا همان ترتیب `ENABLED_SOURCES` است؛ crt.sh باید آخر بماند.

- **رایگان، بدون کلید:** `subdomaincenter`، `anubis`، `hackertarget`، `certspotter`، `wayback`، `crtsh`.
- **باینری محلی اختیاری:** `subfinder` (پین‌شده v2.17.0؛ `SUBFINDER_BIN` را تنظیم کنید یا آن را در `PATH` قرار دهید).
- **کلیدهای API اختیاری:** `chaos` و `virustotal`. اگر کلیدی نباشد، آن منبع با یک هشدار رد می‌شود و در `raw.skipped_sources` ثبت می‌شود.

پیش‌فرض کد فقط `crtsh` است. `.env.example` فهرست کامل بدون کلید را نشان می‌دهد؛ آن را فقط پس از موفقیت تست‌های worker و یک اجرای دستی فعال کنید. subfinder هرگز به‌صورت پیش‌فرض فعال نیست.

### حل DNS

DNS یک کار جداگانه است و هرگز بعد از کشف زنجیره نمی‌شود. `dnsx` را نصب کنید (برای مثال `go install github.com/projectdiscovery/dnsx/cmd/dnsx@latest`) و `worker/resolvers.txt` را به‌روز نگه دارید. سپس از صفحه Queue داشبورد یک کار با مرحله **DNS resolution** صف کنید. worker هر نام هاست ذخیره‌شده برای دامنه برنامه را می‌خواند و یک ورودی به ازای هر هاست ارسال می‌کند.

سه timestamp معانی متفاوت دارند:

- `last_seen` فقط زمانی تغییر می‌کند که کشف دوباره نام هاست را پیدا کند.
- `last_resolved_at` فقط زمانی تغییر می‌کند که DNS پاسخ دهد.
- `dns_checked_at` هر زمان DNS پرسیده شود تغییر می‌کند، از جمله پاسخ منفی.

شکست dnsx کار را با خطا در کارت خلاصه DNS کامل می‌کند و هیچ هاستی را unresolved علامت نمی‌زند یا پاسخ موجودش را تغییر نمی‌دهد. worker همچنین `dns_status` هر هاست را گزارش می‌کند (`resolved` / `nxdomain` / `error`، از dnsx `-rcode noerror,nxdomain`): فقط NXDOMAIN صریح یک هاست را به unresolved تبدیل می‌کند و رویداد تغییر ثبت می‌کند، در حالی که timeoutها و جستجوهای غیرقطعی وضعیت ذخیره‌شده را حفظ می‌کنند. نسخه‌های قدیمی‌تر dnsx که خطوط JSON مربوط به NXDOMAIN را حذف می‌کنند، آن هاست‌ها را `error` گزارش می‌کنند.

### بررسی HTTP

HTTP یک کار جداگانه است و هرگز بعد از DNS زنجیره نمی‌شود. `httpx` پروژه ProjectDiscovery را نصب کنید (برای مثال `go install github.com/projectdiscovery/httpx/cmd/httpx@latest`) و مطمئن شوید `HTTPX_BIN` به آن اشاره می‌کند، نه به بسته `httpx` پایتون. worker بنر نسخه را در startup بررسی می‌کند و باینری قدیمی‌تر از `HTTPX_MIN_VERSION` را رد می‌کند.

فقط هاست‌هایی که در `HTTP_DNS_RECENCY_DAYS` حل شده‌اند، روی پورت‌های `HTTPX_PORTS` (پیش‌فرض 80 و 443) بررسی می‌شوند. یک ردیف به ازای هر host+port ذخیره می‌شود:

- هاستی که پاسخ نمی‌دهد در `checked` شمرده می‌شود، نه به‌عنوان سرویس ذخیره می‌شود.
- ریدایرکت‌ها فقط وقتی دنبال می‌شوند که روی همان هاست بمانند (`-fhr`)، با محدودیت `HTTPX_MAX_REDIRECTS`. `Location` خارج از هاست به‌عنوان URL نهایی ثبت می‌شود اما هرگز درخواست نمی‌شود، بنابراین اسکن نمی‌تواند از طریق ریدایرکت از محدوده خارج شود.
- صفحه‌ای که پاسخ‌دهی را متوقف کند، پس از سه اجرای کامل که واقعاً آن را بررسی کرده‌اند به‌عنوان stale علامت می‌خورد و وقتی دوباره پاسخ دهد بهبود می‌یابد. هیچ چیز حذف نمی‌شود.
- سرویس‌هایی که یک امضای ترکیبی مشترک (status + title + size bucket + favicon) را در سهم معناداری از یک دامنه به اشتراک می‌گذارند، به‌عنوان wildcard/parked علامت می‌خورند.
- ردیف پورت 80 که URL نهایی‌اش پورت دیگر همان هاست است، به‌عنوان ریدایرکت خواهر (sibling redirect) علامت می‌خورد و در داشبورد کم‌رنگ می‌شود.

`HTTPX_ENABLED=false` را تنظیم کنید تا کارهای HTTP فوراً با پیام واضح و بدون بررسی چیزی شکست بخورند. کارها را از صفحه Queue صف کنید؛ کاری که قبل از اجرای DNS صف شده باشد با پیام "run DNS first" کامل می‌شود نه خالی بودن بی‌صدا.

گواهی‌های TLS در همان اجرای httpx (`-tls-grab`، بدون درخواست اضافه) وقتی هم `HTTPX_TLS_GRAB` ورکر (پیش‌فرض `true`) و هم تنظیم `tls_enabled` برنامه روشن باشد، گرفته می‌شوند. issuer، SANها، بازه اعتبار و اثر انگشت sha256 گواهی برگ در سرویس ذخیره می‌شود؛ تمدید با همان نام‌ها رویداد تغییر نیست، اما تغییر subject/SAN هست (`cert_changed`). SANهای داخل محدوده به‌عنوان کاندیدهای هاست جدید با منبع `tls` بازخورد داده می‌شوند. اسکرین‌شات و banner grabbing پیاده‌سازی نشده‌اند.

### اسکن پورت

پورت‌ها اولین مرحله فعال واضح است و دو بار opt-in است: برنامه باید `ports_authorized` را تنظیم کند (تنظیمات برنامه؛ این مرحله را هم فعال می‌کند)، و worker باید با `PORTS_ENABLED=true` اجرا شود (پیش‌فرض `false`). تا وقتی هر یک از این دروازه‌ها خاموش است، کارهای پورت با پیامی که مانع را نام می‌برد کامل می‌شوند و هیچ چیز اسکن نمی‌شود؛ در یک زنجیره، کار پورت مسدود شده HTTP را متوقف نمی‌کند.

`naabu` پروژه ProjectDiscovery را نصب کنید و در صورت نیاز `NAABU_BIN` را به آن اشاره دهید. worker هر IP واجد شرایط یکتا را یک بار اسکن می‌کند (به‌صورت پیش‌فرض connect scan — `NAABU_SCAN_TYPE=c`؛ SYN نیاز به دسترسی raw socket دارد)، با نرخ/timeout/concurrency محافظه‌کارانه از متغیرهای محیطی:

- واجد شرایط بودن توسط API تعیین می‌شود: IPهای حل‌شده داخل محدوده که در `PORTS_RECENCY_DAYS` (پیش‌فرض 14) اخیر در پروفایل فعلی برنامه بررسی پورت نشده‌اند. تغییر پروفایل IPها را زودتر دوباره بررسی می‌کند.
- پروفایل‌ها به ازای هر برنامه: `top100` (100 پورت رایج، پیش‌فرض)، `top1000`، یا `full` (هر 65535 پورت، فقط با انتخاب صریح).
- IPهای CDN/WAF (تشخیص naabu) به 80/443 محدود می‌شوند، هم توسط خود naabu و هم دوباره توسط API، و `is_cdn` علامت می‌خورند. پورت‌های بسته ذخیره نمی‌شوند.
- پورت‌های باز جدید رویدادهای `port_new` ثبت می‌کنند (یک بار به ازای هر IP+port، برای هاست‌هایی که از آخرین اجرای پورت‌ها اولین بار دیده شده‌اند در `host_new` ادغام می‌شود)، با اولین اجرای کامل به ازای هر دامنه به‌عنوان baseline آرام.

### سینتکس جستجو

جعبه جستجوی صفحه Data (و `GET /data?q=…`) عبارت‌های سبک Shodan را می‌پذیرد، همه با AND: `tech:wordpress`، `port:443` (پورت سرویس HTTP *یا* پورت باز)، `status:200`، `title:login`، `domain:example.com`، `new:7d` (یا `new:` خالی برای تغییرات تأییدنشده در هر سن)، `cdn:false`. کلمات خالی نام هاست‌ها، CNAMEها، نام برنامه‌ها و عنوان سرویس‌ها را جستجو می‌کنند؛ گیومه دوتایی عبارت‌ها را کنار هم نگه می‌دارد (`title:"login page"`). سینتکس نامعتبر پیام دوستانه‌ای با فهرست کلیدها برمی‌گرداند. همین سینتکس فهرست هاست‌ها، شمارش‌ها، نمای سرویس‌ها (`/data/services`)، فهرست HTTP برنامه و خروجی CSV (`/data/export.csv`، streamed، formula-escaped، محدود به `EXPORT_MAX_ROWS`) را هدایت می‌کند. هنوز کلید `finding:` وجود ندارد — هیچ یافته‌ای جمع‌آوری نمی‌شود.

### پیکربندی

| متغیر | استفاده‌کننده | هدف |
| --- | --- | --- |
| `DATABASE_URL` | API | رشته اتصال Postgres |
| `WORKER_TOKEN` | API، Worker | راز مشترک برای احراز هویت worker |
| `JOB_LEASE_SECONDS` | API | مدت lease کار claim‌شده قبل از انقضا؛ worker با heartbeat آن را تمدید می‌کند (پیش‌فرض 120، heartbeat پیشنهادی lease/3) |
| `STUCK_JOB_TIMEOUT_SECONDS` | API | fallback قدیمی برای کارهای claim‌شده قبل از lease: ثانیه‌هایی که یک کار می‌تواند بدون lease در وضعیت `running` بماند تا دوباره در صف قرار گیرد (پیش‌فرض 1800) |
| `MAX_JOB_ATTEMPTS` | API | تعداد claimها قبل از اینکه یک کار گیرکرده failed شود (پیش‌فرض 3) |
| `CHANGE_EVENT_RETENTION_DAYS` | API | تعداد روزهایی که رویدادهای تغییر نگه داشته می‌شوند قبل از حذف (پیش‌فرض 90) |
| `HTTP_DNS_RECENCY_DAYS` | API | فقط هاست‌هایی که در این تعداد روز اخیر resolve شده‌اند واجد شرایط HTTP هستند (پیش‌فرض 30) |
| `PORTS_RECENCY_DAYS` | API | IPهایی که در این تعداد روز اخیر با پروفایل فعلی اسکن پورت شده‌اند رد می‌شوند (پیش‌فرض 14) |
| `EXPORT_MAX_ROWS` | API | حداکثر ردیف در یک خروجی CSV؛ مجموعه‌های بزرگ‌تر باید فیلترها را محدود کنند (پیش‌فرض 50000) |
| `CORS_ALLOWED_ORIGINS` | API | فهرست جدا‌شده با کاما از originهای دقیق مرورگر (scheme + host + port) مجاز برای CORS؛ در صورت خالی بودن به‌صورت پیش‌فرض رد می‌شود، wildcard/ورودی‌های بدشکل startup را fail می‌کنند (DEPLOY.md را ببینید) |
| `API_URL` | Worker، Dashboard | آدرس پایه API؛ worker به‌جز localhost به HTTPS نیاز دارد |
| `ENABLED_SOURCES` | Worker | نام منابع جدا‌شده با کاما به ترتیب اجرا (پیش‌فرض `crtsh`) |
| `POLL_INTERVAL_SECONDS` | Worker | ثانیه‌های انتظار وقتی کاری وجود ندارد (پیش‌فرض 5) |
| `JOB_HEARTBEAT_INTERVAL_SECONDS` | Worker | سقف فاصله تمدید lease کار claim‌شده توسط worker هنگام اجرا (پیش‌فرض 30؛ نام مستعار `JOB_HEARTBEAT_SECONDS`؛ پیشنهاد API در زمان claim برابر lease/3 است و مقدار بیشتر تکرار برنده است) |
| `SOURCE_DELAY_SECONDS` | Worker | فاصله بین منابع تا هرگز هم‌زمان به providerها درخواست نرسد (پیش‌فرض 2) |
| `SOURCE_TIMEOUT_SECONDS` | Worker | timeout پیش‌فرض ارسال‌شده به هر منبع (پیش‌فرض 60) |
| `SOURCE_RETRY_ATTEMPTS` | Worker | تلاش‌های HTTP اضافه داخل یک منبع (پیش‌فرض 1) |
| `SOURCE_MAX_BYTES` | Worker | سقف پیش‌فرض پاسخ منبع (پیش‌فرض 10 MiB) |
| `WAYBACK_MAX_BYTES` | Worker | سقف پاسخ Wayback (پیش‌فرض 20 MiB) |
| `CRTSH_MAX_BYTES` | Worker | سقف پاسخ crt.sh (پیش‌فرض 20 MiB) |
| `CHAOS_API_KEY` | Worker | کلید اختیاری Chaos؛ بدون آن منبع رد می‌شود |
| `VIRUSTOTAL_API_KEY` | Worker | کلید اختیاری VirusTotal؛ بدون آن منبع رد می‌شود |
| `VIRUSTOTAL_LIMIT` | Worker | اندازه صفحه اول VirusTotal (پیش‌فرض 40) |
| `SUBFINDER_BIN` | Worker | نام یا مسیر کامل اجرایی subfinder |
| `SUBFINDER_TIMEOUT_SECONDS` | Worker | timeout سخت subprocess subfinder (پیش‌فرض 90) |
| `DNSX_BIN` | Worker | نام یا مسیر کامل اجرایی dnsx (پیش‌فرض `dnsx`) |
| `DNSX_THREADS` | Worker | تعداد threadهای worker در dnsx (پیش‌فرض 100) |
| `DNSX_RATE_LIMIT` | Worker | تعداد کوئری dnsx در ثانیه (پیش‌فرض 200) |
| `DNSX_RETRY` | Worker | تعداد تلاش مجدد dnsx برای هر نام (پیش‌فرض 2) |
| `DNSX_TIMEOUT_SECONDS` | Worker | timeout سخت subprocess dnsx (پیش‌فرض 120) |
| `DNSX_RESOLVERS_FILE` | Worker | مسیر فهرست resolver، نسبت به `worker/` (پیش‌فرض `resolvers.txt`) |
| `HTTPX_ENABLED` | Worker | کلید خاموش‌کننده سراسری HTTP؛ `false` کارهای HTTP را بدون بررسی fail می‌کند (پیش‌فرض `true`) |
| `HTTPX_TLS_GRAB` | Worker | گرفتن گواهی TLS هنگام بررسی HTTP؛ همچنین به ازای هر برنامه با `tls_enabled` کنترل می‌شود (پیش‌فرض `true`) |
| `HTTPX_BIN` | Worker | نام یا مسیر کامل httpx پروژه ProjectDiscovery (پیش‌فرض `httpx`) |
| `HTTPX_MIN_VERSION` | Worker | رد باینری httpx قدیمی‌تر (پیش‌فرض `1.6.0`) |
| `HTTPX_PORTS` | Worker | پورت‌های بررسی‌شده در مرحله HTTP (پیش‌فرض `80,443`) |
| `HTTPX_THREADS` | Worker | تعداد threadهای worker در httpx (پیش‌فرض 50) |
| `HTTPX_RATE_LIMIT` | Worker | درخواست‌های httpx در ثانیه (پیش‌فرض 150) |
| `HTTPX_TIMEOUT_SECONDS` | Worker | timeout هر درخواست (پیش‌فرض 10) |
| `HTTPX_MAX_RUNTIME_SECONDS` | Worker | سقف سخت برای یک اجرای HTTP (پیش‌فرض 1800) |
| `HTTPX_MAX_HOSTS` | Worker | رد اجرای HTTP بالاتر از این تعداد هاست (پیش‌فرض 5000) |
| `HTTPX_MAX_REDIRECTS` | Worker | سقف ریدایرکت same-host (پیش‌فرض 5) |
| `HTTPX_RESPONSE_READ_BYTES` | Worker | بایت‌های بدنه خوانده‌شده برای hashing و تشخیص تکنولوژی (پیش‌فرض 65536) |
| `PORTS_ENABLED` | Worker | kill-switch سراسری پورت‌ها؛ `false` کارهای پورت را بدون اسکن به‌عنوان blocked کامل می‌کند (پیش‌فرض `false`) |
| `NAABU_BIN` | Worker | نام یا مسیر کامل اجرایی naabu (پیش‌فرض `naabu`) |
| `NAABU_SCAN_TYPE` | Worker | اسکن connect با `c` (پیش‌فرض) یا اسکن SYN با `s` در صورت داشتن دسترسی |
| `NAABU_RATE` | Worker | بسته‌های naabu در ثانیه (پیش‌فرض 200) |
| `NAABU_THREADS` | Worker | threadهای عمومی worker در naabu (پیش‌فرض 25) |
| `NAABU_TIMEOUT_MS` | Worker | timeout هر پورت به میلی‌ثانیه (پیش‌فرض 1000) |
| `NAABU_RETRIES` | Worker | تلاش مجدد naabu برای هر پورت (پیش‌فرض 1) |
| `NAABU_MAX_RUNTIME_SECONDS` | Worker | سقف سخت برای یک اجرای پورت (پیش‌فرض 1800) |
| `NAABU_MAX_IPS` | Worker | رد/قطع اجرای پورت بالاتر از این تعداد IP (پیش‌فرض 5000) |
| `API_TIMEOUT_SECONDS` | Worker | timeout درخواست API (پیش‌فرض 30) |
| `RETRY_ATTEMPTS` | Worker | کل تلاش‌های API برای هر درخواست (پیش‌فرض 3) |
| `LOG_LEVEL` | Worker | سطح لاگ stdout (پیش‌فرض `INFO`) |

داشبورد باید API را از طریق Next.js (rewrites یا route handlerها) صدا بزند تا مرورگر همیشه فقط با یک origin صحبت کند. این کار کوکی نشست ادمین را first-party نگه می‌دارد و از مشکلات کوکی cross-site و CSRF جلوگیری می‌کند؛ پس از قرار گرفتن API روی HTTPS، `SESSION_COOKIE_SECURE=true` را تنظیم کنید.

همه رازها را در متغیرهای محیطی نگه دارید و هرگز commit نکنید.

### قراردادهای فرانت‌اند

داشبورد فقط از atomic design استفاده می‌کند: `components/atoms`، `molecules`، `organisms` و `templates`؛ `app/` شامل صفحات است. primitiveهای shadcn/ui همان atoms هستند. پوشه‌های ویژگی مثل `components/programs/` نسازید. [`ARCHITECTURE.md`](ARCHITECTURE.md#frontend-design-structure) را ببینید.

</details>

---

## مشارکت / وضعیت

SurfaceX در **توسعه فعال** است. معماری اصلی تعریف شده و نسخه اول در حال ساخت است.

پس از تثبیت MVP، issueها و PRها پذیرفته می‌شوند.

---

## استفاده مسئولانه

SurfaceX برای تست امنیتی است که مجاز به انجام آن هستید. فقط اهدافی را اسکن کنید که در محدوده برنامه‌ای هستند که مجوز تست آن را دارید، و قوانین هر برنامه درباره محدودیت نرخ و تکنیک‌های مجاز را رعایت کنید. مسئولیت نحوه استفاده از این ابزار با شماست.

---

## مجوز

TBD

</div>
