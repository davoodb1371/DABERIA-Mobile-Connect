# مشخصات مخزن GitHub

- مخزن: `davoodb1371/DABERIA-Mobile-Connect`
- وضعیت مخزن: خصوصی و آماده توسعه
- توضیح کوتاه: `Secure Android companion for DABERIA Enterprise Central`
- نام نمایشی برنامه: `DABERIA Connect`
- شناسه Android: `com.daberia.connect`
- شاخه اصلی: `main`
- موضوع‌ها (Topics): `android`, `java`, `enterprise`, `maintenance-management`, `webview`, `daberia`

## محتوای مخزن

این مخزن شامل سورس کلاینت Android، آزمون‌ها، مستندات و گردش‌کار CI است. بسته یک‌کلیکی Windows در این مخزن Android کپی نمی‌شود؛ آن بسته شامل نصب‌کننده Windows بسیار بزرگ است و مرز فنی سرور و کلاینت موبایل را مخدوش می‌کند. برنامه Android به سرور مرکزی موجود متصل می‌شود.

## گردش‌کار خودکار

فایل `.github/workflows/android-ci.yml` با Push یا Pull Request باید آزمون واحد، Android Lint و ساخت APK آزمایشی را اجرا کند. وضعیت واقعی اجرا باید در زبانه Actions بررسی شود. خروجی Debug در بخش Artifacts اجرای Workflow و فقط برای مدت محدود نگهداری می‌شود. این خروجی Release امضاشده نیست.

## ملاحظات انتشار

کلید امضای برنامه و رمز آن خارج از مخزن و تحت کنترل مالک نگهداری می‌شوند. پیش از انتشار عمومی باید سیاست حریم خصوصی تکمیل و در یک نشانی عمومی میزبانی شود. شناسه برنامه `com.daberia.connect` انتخاب شده است؛ تغییر applicationId پس از انتشار، به‌روزرسانی همان برنامه را مختل می‌کند.
