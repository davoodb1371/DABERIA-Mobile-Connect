package com.daberia.connect;

import java.net.URI;
import java.net.URISyntaxException;
import java.util.Locale;

/** Validates a DABERIA-compatible HTTPS server origin before it is stored or opened. */
public final class ServerAddress {
    private ServerAddress() { }

    public static String normalize(String raw) {
        if (raw == null || raw.trim().isEmpty()) {
            throw new IllegalArgumentException("نشانی سرور را وارد کنید.");
        }

        final URI uri;
        try {
            uri = new URI(raw.trim());
        } catch (URISyntaxException ex) {
            throw new IllegalArgumentException("ساختار نشانی سرور معتبر نیست.");
        }

        if (!"https".equalsIgnoreCase(uri.getScheme())) {
            throw new IllegalArgumentException("فقط نشانی امن HTTPS پذیرفته می‌شود.");
        }
        if (uri.getRawUserInfo() != null || uri.getQuery() != null || uri.getFragment() != null) {
            throw new IllegalArgumentException("نشانی سرور نباید نام کاربری، رمز، پارامتر یا بخش اضافی داشته باشد.");
        }

        String host = uri.getHost();
        if (host == null || host.trim().isEmpty()) {
            throw new IllegalArgumentException("نام یا IP سرور معتبر نیست.");
        }
        host = host.toLowerCase(Locale.ROOT);
        String hostWithoutBrackets = host.replace("[", "").replace("]", "");
        if (hostWithoutBrackets.equals("localhost")
                || hostWithoutBrackets.endsWith(".localhost")
                || hostWithoutBrackets.equals("::1")
                || hostWithoutBrackets.equals("0.0.0.0")
                || hostWithoutBrackets.startsWith("127.")) {
            throw new IllegalArgumentException("این نشانی به خود گوشی اشاره می‌کند. این نسخه هنوز سرور داخلی گوشی را اجرا نمی‌کند؛ نشانی میزبان جداگانه را وارد کنید.");
        }

        String path = uri.getPath();
        if (path != null && !path.isEmpty() && !"/".equals(path)) {
            throw new IllegalArgumentException("فقط نشانی اصلی سرور را وارد کنید؛ مسیر صفحه لازم نیست.");
        }
        int port = uri.getPort();
        if (port != -1 && (port < 1 || port > 65535)) {
            throw new IllegalArgumentException("شماره پورت معتبر نیست.");
        }

        String printableHost = hostWithoutBrackets.contains(":")
                ? "[" + hostWithoutBrackets + "]" : hostWithoutBrackets;
        return "https://" + printableHost + (port == -1 || port == 443 ? "" : ":" + port);
    }
}
