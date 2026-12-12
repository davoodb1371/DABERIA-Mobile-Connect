# مسیر ساخت رایگان DABERIA Connect

## مسیر ابری رایگان GitHub برای مخزن عمومی

طبق مستندات GitHub، استفاده از Runnerهای استاندارد GitHub-hosted در مخازن عمومی رایگان است. Workflow این پروژه از Runner استاندارد `ubuntu-latest` استفاده می‌کند و Runner بزرگ یا Self-hosted پولی را درخواست نمی‌کند.

مخزن تا زمانی که Private است نباید Workflow را اجرا کند؛ در این وضعیت حساب، خطای Billing/Spending نشان داده است. پس از عمومی‌شدن مخزن:

1. به زبانه Actions بروید.
2. Workflow با نام Android CI را انتخاب کنید.
3. روی Run workflow و شاخه main کلیک کنید.
4. پس از پایان موفق، Artifact با نام `DABERIA-Connect-debug-apk` را از همان اجرای Workflow دریافت کنید.

Workflow در حال حاضر فقط `workflow_dispatch` دارد تا تا پیش از عمومی‌شدن مخزن، اجرای خودکار ناموفق تکرار نشود. پس از عمومی‌شدن، می‌توان Push trigger را نیز فعال کرد.

منبع رسمی GitHub:
https://docs.github.com/en/actions/concepts/billing-and-usage

## مسیر جایگزین: ساخت محلی در Windows

از بسته همراه گفتگو با نام `DABERIA-Connect-Free-Local-Build.zip` استفاده کنید:

1. ZIP را کامل Extract کنید.
2. روی `BUILD_DABERIA_CONNECT_FREE.bat` دوبار کلیک کنید.
3. در صورت موفقیت، فایل `DABERIA-Connect-debug.apk` کنار همان Batch قرار می‌گیرد.
4. در صورت شکست، گزارش `DABERIA-CONNECT-BUILD-LOG.txt` برای تشخیص علت ایجاد می‌شود.

این Batch از نصب قبلی JDK و Android SDK و Gradle Wrapper پروژه قبلی DABERIA استفاده می‌کند و برای ساخت، GitHub Actions یا پرداخت ابری لازم ندارد. بالاترین SDK نصب‌شده بین API 26 و 36 را برای Build انتخاب می‌کند و پروژه اصلی را تغییر نمی‌دهد.

## محدودیت انتشار

خروجی Debug فقط برای آزمایش داخلی است. انتشار در کافه‌بازار به Release امضاشده با کلید دائمی مالک، آزمون گوشی واقعی، تکمیل سیاست حریم خصوصی و بازبینی پنل ناشر نیاز دارد. کلید امضا نباید وارد GitHub شود.

## ملاحظات عمومی‌کردن مخزن

با تغییر مخزن از Private به Public، تمام سورس، تاریخچه Commit و تاریخچه/لاگ اجرای Actions برای عموم قابل مشاهده می‌شوند و دیگران می‌توانند مخزن را Fork کنند. فایل‌ها و تاریخچه را پیش از تغییر Visibility بازبینی کنید.
