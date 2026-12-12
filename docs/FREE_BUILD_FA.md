# ساخت رایگان نسخه مستقل دبیریا

مخزن عمومی GitHub از Runner استاندارد `ubuntu-latest` استفاده می‌کند. با Push به `main`، Pull Request به `main` یا اجرای دستی از Actions، خط ساخت Android اجرا می‌شود.

مراحل Workflow:
1. بازیابی سورس Java فشرده‌شده.
2. نصب Java 17، Android SDK 36 و Gradle 8.11.1.
3. اجرای unit test، Android Lint و ساخت APKهای Debug و Release.
4. اجرای آزمون یکپارچگی SQLite روی شبیه‌ساز Android.
5. بارگذاری APK آزمایشی Debug و بسته امضای Release به‌عنوان Artifact با مهلت نگهداری ۱۴ روز.

نسخه Debug فقط برای آزمون داخلی است. APK انتشار باید با کلید خصوصی مالک امضا شود؛ کلید و رمز آن نباید وارد GitHub شوند.

## ساخت محلی در Windows

1. سورس پروژه را کامل Extract کنید.
2. Java 17، Android SDK و Gradle 8.11.1 را نصب کنید.
3. از پوشه پروژه فرمان `gradle :app:assembleDebug` را اجرا کنید.
4. APK خروجی در `app/build/outputs/apk/debug/app-debug.apk` قرار می‌گیرد.

این نسخه برای اجرا به سرور یا اینترنت نیاز ندارد؛ خودِ ساخت محلی Gradle برای دریافت وابستگی‌های اولیه به اینترنت نیاز دارد مگر اینکه آن‌ها از قبل cache شده باشند.
