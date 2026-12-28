<div align="center">

<img src="docs/assets/banner.webp" width="100%" alt="K521 Nexus RGB — آزادسازی حالت‌های پنهان نورپردازی">

# K521 Nexus RGB

<p dir="rtl"><strong>توانایی واقعی نورپردازی کیبورد Redragon K521 را آزاد کنید.</strong></p>
<p dir="rtl">ابزار مستقل ویندوز برای کنترل نورپردازی، توسعه‌یافته بر اساس مهندسی معکوس پروتکل HID و آزمایش روی سخت‌افزار واقعی.</p>

[![Latest release](https://img.shields.io/github/v/release/lombalo/K521-Nexus-RGB?style=flat-square&logo=github&color=7c3aed)](https://github.com/lombalo/K521-Nexus-RGB/releases/latest)
[![Windows](https://img.shields.io/badge/Windows-10%20%2F%2011-0284c7?style=flat-square&logo=windows&logoColor=white)](https://github.com/lombalo/K521-Nexus-RGB/releases/latest)
[![Python](https://img.shields.io/badge/Python-3.10%2B-2563eb?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![License](https://img.shields.io/badge/License-MITNC--1.0-9333ea?style=flat-square)](LICENSE)

[![Download latest release](https://img.shields.io/badge/DOWNLOAD%20FOR%20WINDOWS-7c3aed?style=for-the-badge&logo=github&logoColor=white)](https://github.com/lombalo/K521-Nexus-RGB/releases/latest)

[English](README.md) · **فارسی** · [وب‌سایت پروژه](https://lombalo.github.io/K521-Nexus-RGB/fa/)

[امکانات](#features) · [تصاویر محیط برنامه](#gallery) · [راه‌اندازی](#quick-start) · [جزئیات فنی](#under-the-hood)

</div>

---

<div dir="rtl" align="right">

<a name="features"></a>

## امکانات

حالت‌ها و قابلیت‌هایی را فعال کنید که نرم‌افزار رسمی در اختیارتان قرار نمی‌دهد؛ بدون نیاز به سرویس ابری یا نصب‌کنندهٔ جداگانه برای Nexus.

<table dir="rtl">
<tr>
<td width="50%" valign="top" align="right">
<p dir="rtl" align="right"><strong>🌈 افکت‌های پنهان نورپردازی</strong></p>
رنگین‌کمان متحرک، چهار پالت رنگین‌کمان ثابت، افکت واکنش به فشردن کلید و هشت طرح Sweet Colors در حافظهٔ فیرم‌ور.
</td>
<td width="50%" valign="top" align="right">
<p dir="rtl" align="right"><strong>🎛️ کنترل دقیق افکت‌ها</strong></p>
تنظیم روشنایی، سرعت، جهت حرکت در حالت‌های پشتیبانی‌شده، ترتیب سه رنگ، توقف افکت و خاموش‌کردن نور.
</td>
</tr>
<tr>
<td width="50%" valign="top" align="right">
<p dir="rtl" align="right"><strong>🎨 شخصی‌سازی محیط کار</strong></p>
شش پوسته شامل چهار تم تاریک و دو تم روشن؛ تصویر کاراکتر Nexus پشت دکمه‌های نورپردازی و ذخیره، بارگذاری، ورود و خروج پروفایل‌های نورپردازی.
</td>
<td width="50%" valign="top" align="right">
<p dir="rtl" align="right"><strong>🔬 کارگاه پروتکل</strong></p>
ارسال مستقیم پکت‌های HID، تشخیص مشکلات سخت‌افزاری، تست هدایت‌شده، لاگ کامل و بازیابی خودکار اتصال.
</td>
</tr>
</table>

<details>
<summary><b>مقایسه با نرم‌افزار رسمی Redragon</b></summary>

| قابلیت | نرم‌افزار رسمی | Nexus |
|---|:---:|:---:|
| حالت‌های Horse racing، Three color، Static، Breathing و Spectroscopy | ✅ | ✅ |
| رنگین‌کمان متحرک و ثابت (چهار پالت) | — | ✅ |
| حالت‌های Action key و Sweet Colors | — | ✅ |
| توقف و فریز افکت | — | ✅ |
| دکمهٔ جداگانهٔ خاموشی | فقط اسلایدر | ✅ |
| تنظیم جهت در حالت‌های پشتیبانی‌شده | — | ✅ |
| تنظیم ترتیب سه رنگ | ۵ گزینهٔ تکراری | ۳ ترتیب واقعی |
| پروفایل‌های نورپردازی | محدود | ✅ |
| کارگاه پروتکل و تشخیص خطا | — | ✅ |
| پوسته‌های رابط کاربری | — | ۶ تم |

</details>

<blockquote dir="rtl" align="right">
<p dir="rtl"><strong>نکته — محدودیت فیرم‌ور:</strong> رنگ RGB دلخواه، نورپردازی مستقل هر کلید، افکت زندهٔ نرم‌افزاری، Ambilight و واکنش به موسیقی در دسترس نیستند. برنامه از پالت‌های داخلی کیبورد و گزارش ۸ بایتی HID استفاده می‌کند.</p>
</blockquote>

<a name="gallery"></a>

## تصاویر محیط برنامه

<div align="center">
<img src="docs/screenshots/lighting.png" width="100%" alt="صفحه نورپردازی">
<p><b>نورپردازی</b> · همهٔ افکت‌ها و تنظیمات در یک محیط.</p>
<p dir="rtl">در نسخهٔ 1.12.0 تصویر کاراکتر پشت دکمه‌های نورپردازی قرار گرفته و پنجره در نمایشگرهای بزرگ به‌طور پیش‌فرض با ابعاد ۱۰۲۰ × ۶۸۰ باز می‌شود. بخش About به‌صورت خودکار نسخهٔ جدید را بررسی می‌کند؛ دانلود و نصب تنها با انتخاب شما انجام می‌شود و فایل اجرایی پیش از جایگزینی با SHA-256 منتشرشده در گیت‌هاب بررسی می‌شود. تصاویر این بخش چیدمان پیشین رابط را نشان می‌دهند.</p>
</div>

<table dir="rtl">
<tr>
<td width="50%" align="center"><img src="docs/screenshots/workshop.png" width="100%" alt="کارگاه پروتکل"><br><b>کارگاه پروتکل</b></td>
<td width="50%" align="center"><img src="docs/screenshots/light-theme.png" width="100%" alt="پوسته روشن"><br><b>پوستهٔ روشن</b></td>
</tr>
<tr>
<td align="center"><img src="docs/screenshots/diagnostics.png" width="100%" alt="تشخیص خطا"><br><b>تشخیص خطا</b></td>
<td align="center"><img src="docs/screenshots/profiles.png" width="100%" alt="پروفایل‌ها"><br><b>پروفایل‌ها</b></td>
</tr>
</table>

<a name="quick-start"></a>

## دانلود و راه‌اندازی

۱. **نرم‌افزار رسمی Redragon را یک بار نصب کنید.** درایور فیلتر HID آن ضروری است.

۲. کیبورد را با کابل متصل کنید و نرم‌افزار رسمی را کاملاً ببندید.

۳. از [آخرین نسخهٔ منتشرشده](https://github.com/lombalo/K521-Nexus-RGB/releases/latest)، فایل اجرایی برنامه را دانلود و اجرا کنید.

۴. پس از نمایش وضعیت **CONNECTED**، افکت نورپردازی را انتخاب کنید.

| فایل | کاربرد |
|---|---|
| `K521_Nexus_RGB.exe` | برنامهٔ اصلی و قابل‌حمل |
| `K521_Probe.exe` | ابزار تست کنسولی و بررسی سخت‌افزار |
| `K521-Nexus-RGB-vX.Y.Z-windows-x64.zip` | بستهٔ شامل هر دو برنامه |

**پیش‌نیازها:** ویندوز ۱۰ یا ۱۱، کیبورد Redragon K521 RGB با اتصال سیمی و شناسهٔ `1A2C:473F`. دانگل ۲٫۴ گیگاهرتز با شناسهٔ `1A2C:7FFF` شناسایی می‌شود، اما هنوز آزمایش نشده است.

<blockquote dir="rtl" align="right">
<p dir="rtl"><strong>مهم:</strong> نرم‌افزار رسمی باید نصب باشد اما هم‌زمان با Nexus اجرا نشود؛ هر دو برنامه نمی‌توانند رابط HID را به‌طور هم‌زمان در اختیار بگیرند.</p>
</blockquote>

<a name="under-the-hood"></a>

## جزئیات فنی

پروتکل با مهندسی معکوس درایور رسمی استخراج و بایت‌به‌بایت روی یک K521 واقعی بررسی شده است. مستندات کامل، آدرس توابع درایور و نتایج اندازه‌گیری در [یادداشت‌های پروتکل](docs/PROTOCOL_NOTES.json) در دسترس هستند.

<details>
<summary><b>ساخت از سورس، پروتکل HID و ابزارهای تست</b></summary>

### ساخت از سورس

<div dir="ltr" align="left">

```bat
git clone https://github.com/lombalo/K521-Nexus-RGB.git
cd K521-Nexus-RGB
BUILD_WINDOWS.bat
```

</div>

اسکریپت بیلد پایتون و پیش‌نیازها را آماده می‌کند، ۱۱۶ بررسی آفلاین را اجرا می‌کند و هر دو فایل اجرایی را در پوشهٔ `dist` می‌سازد. برای اجرای مستقیم از سورس از `RUN_WINDOWS.bat` استفاده کنید.

### پروتکل HID (فیرم‌ور 1.00)

کنترل از طریق گزارش ۸ بایتی HID با شناسهٔ گزارش 0x07، مجموعهٔ فروشنده FF01:01 و رابط MI_01 انجام می‌شود.

| دستور | توضیح |
|---|---|
| `07 F0 AA 00 00 00 00 00` | ورود به کنترل نرم‌افزاری |
| `07 F7 <mode-1> <colour> <dir> <speed-1> <bright-1> <sel>` | اعمال حالت نورپردازی |
| `07 FD 00 00 00 00 00 00` | خواندن نسخهٔ فیرم‌ور |
| `07 FB 01 00 00 00 00 00` | خواندن جدول اسلات‌های ماکرو |

- حالت‌های فیرم‌ور: ۱ مسابقه‌ای، ۳ سه‌رنگ، ۴ ثابت، ۵ تنفسی، ۶ طیفی، ۷ رنگین‌کمان، ۸ واکنش به کلید، ۹ طرح‌های ذخیره‌شده و ۱۰ خاموشی/توقف. حالت ۲ تکرار حالت ۱ است؛ اعداد بالاتر از ۱۰ دور می‌زنند.
- روشنایی: بایت ۰ خاموش، ۱ کم، ۲ متوسط، ۳ زیاد. بایت ۴ به حالت Horse racing با حداکثر روشنایی منتهی می‌شود.
- سرعت: ۰ کندترین تا ۳ سریع‌ترین؛ جهت در Horse racing و Spectroscopy کار می‌کند، نه Rainbow.
- رنگ‌ها از ایندکس پالت انتخاب می‌شوند؛ بایت‌های RGB دلخواه تأثیری ندارند.
- رنگین‌کمان ثابت با ارسال Rainbow و سپس Off پس از ۵۰۰ میلی‌ثانیه ساخته می‌شود. بایت سرعت، یکی از چهار پالت فریز‌شدهٔ آزمایش‌شده را تعیین می‌کند.

### تشخیص خطا و تست

- کارگاه: تست مسیر پاسخ، نسخهٔ فیرم‌ور، جدول ماکرو، روشنایی، سرعت، جهت، پالت‌ها و ارسال پکت خام.
- تشخیص خطا: اسکن HID، ذخیرهٔ اطلاعات دستگاه، تست هدایت‌شده، لاگ کامل و بازیابی خودکار اتصال.
- ابزار کنسولی: حالت `--auto` تست‌های معمول و حالت `--full` حدود ۱۹ هزار پکت برای بررسی دامنهٔ پارامترها می‌فرستد؛ خروجی در `probe_report.txt` ذخیره می‌شود.

<div dir="ltr" align="left">

```bat
python run.py --selftest
python run.py --selftest --gui
python run.py --mock
K521_Probe.exe --auto
K521_Probe.exe --full
```

</div>

### ساختار پروژه

| مسیر | کاربرد |
|---|---|
| `run.py` | نقطهٔ ورود برنامه |
| `app/config.py` | ثابت‌ها، حالت‌ها و پالت‌ها |
| `app/core/protocol.py` | ساخت و خواندن پکت‌ها |
| `app/core/device.py` | ارتباط HID و دستگاه شبیه‌سازی‌شده |
| `app/core/profiles.py` | پروفایل‌های JSON |
| `app/ui/main_window.py` | رابط کاربری |
| `tools/` | ابزار تست و پراب |
| `re/` | ابزارهای تحلیل با Ghidra |
| `docs/PROTOCOL_NOTES.json` | نتایج اندازه‌گیری و مستندات پروتکل |
| `profiles/` | نمونه پروفایل‌ها |

</details>

## رفع مشکلات رایج

| مشکل | راه‌حل |
|---|---|
| دستگاه پیدا نمی‌شود | درایور رسمی را نصب، نرم‌افزار رسمی را ببندید، کیبورد را مجدداً وصل کنید و Reconnect را بزنید. |
| خطای NOT RESPONDING یا 0x1F | برنامهٔ رسمی را ببندید و کابل را دوباره متصل کنید. Nexus مسیرهای جایگزین گزارش HID و بازیابی خودکار را امتحان می‌کند. |
| رنگ انتخاب‌شده متفاوت است | فقط رنگ‌های پالت داخلی هر حالت قابل انتخاب‌اند؛ از تست Static colours by index استفاده کنید. |
| خطای بیلد مرتبط با hid | بستهٔ صحیح `hidapi` است، نه `hid`. اسکریپت بیلد بستهٔ ناسازگار را حذف می‌کند. |

برای جزئیات تاریخی پراب‌ها، پالت‌ها و تغییرات نسخه‌های قبلی، [یادداشت‌های فارسی پیشین](README_FA.txt) نیز حفظ شده‌اند.

---

## سپاس و مجوز

از **عرفان** بابت ایدهٔ اولیه، آزمایش برنامه روی کیبورد خودش، دیباگ و گزارش‌های میدانی تشکر می‌کنم.

پروژه تحت [مجوز MIT + NO CLAUDE (MITNC-1.0)](LICENSE) منتشر شده است؛ با محدودیت‌های مشخص‌شده در متن مجوز.

این پروژه مستقل و غیررسمی است و هیچ وابستگی یا تأییدیه‌ای از Redragon ندارد. نرم‌افزار رسمی در مخزن منتشر نمی‌شود و فقط اطلاعات اندازه‌گیری‌شدهٔ پروتکل در دسترس است.

</div>

<div align="center">

[بازگشت به بالا](#k521-nexus-rgb) · [English](README.md) · [گزارش مشکل](https://github.com/lombalo/K521-Nexus-RGB/issues)

</div>
