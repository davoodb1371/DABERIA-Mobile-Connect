# ساخت رایگان DABERIA Connect

## وضعیت فعلی

مخزن عمومی است و آخرین اجرای CI موفق، اجرای #22 است:

https://github.com/davoodb1371/DABERIA-Mobile-Connect/actions/runs/48931916505

این اجرا آزمون‌های واحد، Android Lint و ساخت APK آزمایشی را با موفقیت انجام داد و Artifact زیر را بارگذاری کرد:

- `DABERIA-Connect-debug-apk`
- `DABERIA-Connect-lint-report`

نسخه Debug برای تست داخلی است و Release امضاشده برای بازار نیست.

## ساخت ابری رایگان GitHub

Workflow از Runner استاندارد `ubuntu-latest` استفاده می‌کند. GitHub استفاده از Runnerهای استاندارد را در مخازن عمومی رایگان و نامحدود اعلام کرده است:

https://docs.github.com/en/actions/concepts/billing-and-usage

Workflow با Push به شاخه `main`، Pull Request به `main` یا اجرای دستی از Actions شروع می‌شود. در صفحه اجرا، Artifact با نام `DABERIA-Connect-debug-apk` قابل دریافت است. Artifactها موقت هستند؛ برای این پروژه مدت نگهداری ۱۴ روز تنظیم شده است.

## ساخت محلی در Windows

همراه گفتگو، بسته `DABERIA-Connect-Free-Local-Build.zip` آماده شده است:

1. ZIP را کامل Extract کنید.
2. روی `BUILD_DABERIA_CONNECT_FREE.bat` دوبار کلیک کنید.
3. در صورت موفقیت، فایل `DABERIA-Connect-debug.apk` کنار همان Batch قرار می‌گیرد.
4. در صورت شکست، گزارش `DABERIA-CONNECT-BUILD-LOG.txt` برای تشخیص علت ایجاد می‌شود.

این روش از JDK و Android SDK نصب‌شده روی رایانه Windows استفاده می‌کند و به پرداخت ابری نیاز ندارد.

## پیش از انتشار عمومی در بازار

خروجی Debug فقط برای آزمایش داخلی است. انتشار در کافه‌بازار به آزمون گوشی واقعی، اتصال به سرور واقعی سازمان، بررسی مدل اعتماد CA داخلی، سیاست حریم خصوصی تکمیل‌شده و عمومی، و Release امضاشده با کلید دائمی مالک نیاز دارد. کلید امضا نباید وارد GitHub شود.
