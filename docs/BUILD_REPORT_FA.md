# گزارش ساخت نهایی DABERIA Connect

- تاریخ: ۱۲ دسامبر ۲۰۲۶
- مخزن: https://github.com/davoodb1371/DABERIA-Mobile-Connect
- شاخه: `main`
- اجرای CI: [Android CI #22](https://github.com/davoodb1371/DABERIA-Mobile-Connect/actions/runs/48931916505)
- نتیجه: موفق
- Commit: `eb9d59b2a6967ba23e6686810e05a9935d7a7ed5`

## مراحل موفق

- Checkout source
- Set up Java 17
- Verify preinstalled Android SDK
- Install Android 16 SDK packages
- Set up Gradle 8.11.1
- `:app:testDebugUnitTest`
- `:app:lintDebug`
- `:app:assembleDebug`
- Upload debug APK
- Upload Lint report

خروجی Gradle: `BUILD SUCCESSFUL`.

## Lint

گزارش نهایی ۲ هشدار دارد:

1. فعال بودن JavaScript برای اجرای رابط وب موجود DABERIA. WebView به مبدأ HTTPS تنظیم‌شده محدود شده، دسترسی فایل/محتوا و کوکی ثالث مسدود است.
2. اعتماد به گواهی‌های CA نصب‌شده توسط کاربر برای پشتیبانی از گواهی ریشه Caddy مخصوص هر سازمان. این تنظیم به سایر CAهای کاربر نیز اعتماد می‌کند و certificate pinning نیست.

هشدارهای منابع بدون استفاده، آیکن تک‌رنگ، جهت RTL، پوشه منابع نسخه‌بندی‌شده و قوانین پشتیبان‌گیری قدیمی‌تر رفع شدند.

## Artifact و فایل تحویلی

- Artifact: `DABERIA-Connect-debug-apk`
- نوع: APK با امضای Debug
- شناسه برنامه: `com.daberia.connect`
- نسخه: `1.0.0`, versionCode `1`
- SHA-256 فایل APK نهایی: `5a385a0f7a0c05fd412299e8c37331899631d5d8b04b7d93f42d7dea7782ea65`

## محدودیت قبل از بازار

این خروجی هنوز روی گوشی واقعی و سرور زنده شرکت آزمایش نشده است. کلید امضای Release دائمی مالک، اطلاعات ناشر، سیاست حریم خصوصی عمومی و کامل و فرآیند بازبینی بازار باقی مانده‌اند.
