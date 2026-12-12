# مسیر ساخت رایگان DABERIA Connect در ویندوز

برای جلوگیری از وابستگی به هزینه یا محدودیت GitHub-hosted Actions، فایل Workflow ابری از این مخزن حذف شده است. مخزن همچنان Private است.

## روش پیشنهادی برای مالک همین محیط

از بسته همراه گفتگو با نام `DABERIA-Connect-Free-Local-Build.zip` استفاده کنید:

1. ZIP را کامل Extract کنید.
2. روی `BUILD_DABERIA_CONNECT_FREE.bat` دوبار کلیک کنید.
3. در صورت موفقیت، فایل `DABERIA-Connect-debug.apk` کنار همان Batch قرار می‌گیرد.
4. در صورت شکست، گزارش `DABERIA-CONNECT-BUILD-LOG.txt` برای تشخیص علت ایجاد می‌شود.

این Batch از نصب قبلی JDK و Android SDK و Gradle Wrapper پروژه قبلی DABERIA استفاده می‌کند و برای ساخت، GitHub Actions یا پرداخت ابری لازم ندارد. بالاترین SDK نصب‌شده بین API 26 و 36 را برای Build انتخاب می‌کند و پروژه اصلی را تغییر نمی‌دهد.

## محدودیت

این خروجی Debug برای آزمایش داخلی است. انتشار در کافه‌بازار به Release امضاشده با کلید دائمی مالک، آزمون گوشی واقعی، تکمیل سیاست حریم خصوصی و بازبینی پنل ناشر نیاز دارد. کلید امضا نباید وارد GitHub شود.

## گزینه ابری رایگان جایگزین

Appcircle در صفحه قیمت‌گذاری Starter را با ۲۰ Build در ماه و سقف ۳۰ دقیقه برای هر Build معرفی می‌کند. مستندات آن اتصال به GitHub خصوصی از طریق GitHub App را پشتیبانی می‌کند. ثبت‌نام Appcircle نیازمند ایمیل سازمانی است. پیش از اتصال، شرایط استفاده و دسترسی سرویس از شبکه خودتان را بررسی کنید و هیچ طرح پولی یا روش پرداختی فعال نکنید.

- قیمت‌گذاری: https://appcircle.io/pricing
- اتصال GitHub خصوصی: https://docs.appcircle.io/build/manage-the-connections/connection-guides/connecting-to-github
