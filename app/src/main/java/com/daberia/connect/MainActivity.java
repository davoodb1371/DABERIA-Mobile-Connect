package com.daberia.connect;

import android.Manifest;
import android.app.Activity;
import android.app.AlertDialog;
import android.app.DownloadManager;
import android.content.ActivityNotFoundException;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.security.KeyChain;
import android.view.Gravity;
import android.view.View;
import android.view.Window;
import android.view.WindowInsets;
import android.webkit.CookieManager;
import android.webkit.DownloadListener;
import android.webkit.SslErrorHandler;
import android.webkit.URLUtil;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.net.http.SslError;
import android.util.Base64;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import com.chaquo.python.PyObject;
import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;

import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.net.HttpURLConnection;
import java.net.URI;
import java.net.URL;
import java.security.MessageDigest;
import java.security.cert.CertificateFactory;
import java.security.cert.X509Certificate;
import java.util.Locale;

/** Secure Android client for any HTTPS-hosted, DABERIA-compatible server. */
public class MainActivity extends Activity {
    private static final String PREFS = "daberia_connect_settings";
    private static final String PREF_SERVER = "server_origin";
    private static final String PREF_LOCAL_MODE = "local_personal_mode";
    private static final int REQ_CERTIFICATE = 2101;
    private static final int REQ_INSTALL_CERTIFICATE = 2102;
    private static final int REQ_WEB_FILE = 2103;
    private static final int REQ_WRITE_STORAGE = 2104;

    private static final int TEAL = Color.rgb(15, 118, 110);
    private static final int DARK = Color.rgb(18, 52, 59);
    private static final int BG = Color.rgb(243, 247, 247);
    private static final int INK = Color.rgb(24, 42, 50);
    private static final int MUTED = Color.rgb(93, 112, 121);

    private EditText serverInput;
    private TextView statusView;
    private Button connectButton;
    private Button localServerButton;
    private volatile boolean localServerActive = false;
    private volatile boolean localServerStarting = false;
    private ProgressBar progressBar;
    private WebView webView;
    private ValueCallback<Uri[]> filePathCallback;
    private String serverOrigin;
    private PendingDownload pendingDownload;

    private static final class PendingDownload {
        final String url;
        final String userAgent;
        final String contentDisposition;
        final String mimeType;

        PendingDownload(String url, String userAgent, String contentDisposition, String mimeType) {
            this.url = url;
            this.userAgent = userAgent;
            this.contentDisposition = contentDisposition;
            this.mimeType = mimeType;
        }
    }
    private android.window.OnBackInvokedCallback backCallback;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        Window window = getWindow();
        window.setStatusBarColor(TEAL);
        window.setNavigationBarColor(DARK);
        if (Build.VERSION.SDK_INT >= 29) {
            window.setNavigationBarContrastEnforced(true);
        }
        serverOrigin = getPreferences(Context.MODE_PRIVATE).getString(PREF_SERVER, "");
        boolean restorePersonalServer = getPreferences(Context.MODE_PRIVATE).getBoolean(PREF_LOCAL_MODE, false);
        if (restorePersonalServer) {
            startLocalPersonalServer(true);
        } else {
            showSetupScreen(getIntent() != null && getIntent().getBooleanExtra("show_setup", false));
        }
        if (Build.VERSION.SDK_INT >= 33) {
            backCallback = this::handleBack;
            getOnBackInvokedDispatcher().registerOnBackInvokedCallback(
                    android.window.OnBackInvokedDispatcher.PRIORITY_DEFAULT, backCallback);
        }
    }

    private int dp(float value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }

    private GradientDrawable rounded(int fill, int stroke, int radiusDp) {
        GradientDrawable drawable = new GradientDrawable();
        drawable.setColor(fill);
        drawable.setCornerRadius(dp(radiusDp));
        if (stroke != Color.TRANSPARENT) drawable.setStroke(dp(1), stroke);
        return drawable;
    }

    private TextView text(String value, float size, int color, boolean bold) {
        TextView view = new TextView(this);
        view.setText(value);
        view.setTextSize(size);
        view.setTextColor(color);
        view.setGravity(Gravity.END);
        view.setTextDirection(View.TEXT_DIRECTION_RTL);
        if (bold) view.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        return view;
    }

    private Button actionButton(String label, boolean primary) {
        Button button = new Button(this);
        button.setText(label);
        button.setTextSize(14);
        button.setAllCaps(false);
        button.setTextColor(primary ? Color.WHITE : TEAL);
        button.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        button.setBackground(rounded(primary ? TEAL : Color.WHITE,
                primary ? TEAL : Color.rgb(190, 215, 212), 14));
        button.setMinHeight(dp(52));
        button.setPadding(dp(14), dp(8), dp(14), dp(8));
        return button;
    }

    private void applySystemInsets(View root) {
        if (Build.VERSION.SDK_INT >= 30) {
            root.setOnApplyWindowInsetsListener((view, insets) -> {
                android.graphics.Insets bars = insets.getInsets(WindowInsets.Type.systemBars());
                view.setPadding(dp(18) + bars.left, dp(12) + bars.top,
                        dp(18) + bars.right, dp(12) + bars.bottom);
                return insets;
            });
            root.requestApplyInsets();
        } else {
            root.setPadding(dp(18), dp(18), dp(18), dp(18));
            root.setFitsSystemWindows(true);
        }
    }

    private void showSetupScreen(boolean force) {
        if (webView != null) {
            webView.stopLoading();
            webView.destroy();
            webView = null;
        }

        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        scroll.setBackgroundColor(BG);
        LinearLayout page = new LinearLayout(this);
        page.setOrientation(LinearLayout.VERTICAL);
        page.setGravity(Gravity.CENTER_HORIZONTAL);
        applySystemInsets(page);
        scroll.addView(page, new ScrollView.LayoutParams(
                ScrollView.LayoutParams.MATCH_PARENT, ScrollView.LayoutParams.MATCH_PARENT));

        TextView brand = text("DABERIA", 28, TEAL, true);
        brand.setGravity(Gravity.CENTER);
        brand.setLetterSpacing(0.04f);
        page.addView(brand, matchWrap());

        TextView subtitle = text("CONNECT  ·  PERSONAL & ORGANIZATION", 10, MUTED, true);
        subtitle.setGravity(Gravity.CENTER);
        subtitle.setTextDirection(View.TEXT_DIRECTION_LTR);
        LinearLayout.LayoutParams subtitleParams = matchWrap();
        subtitleParams.topMargin = dp(2);
        page.addView(subtitle, subtitleParams);

        TextView intro = text("دسترسی امن به سامانه دبیریا برای استفاده شخصی، مجموعه‌ها و سازمان‌ها", 16, INK, true);
        intro.setGravity(Gravity.CENTER);
        intro.setLineSpacing(dp(4), 1.0f);
        LinearLayout.LayoutParams introParams = matchWrap();
        introParams.topMargin = dp(18);
        introParams.bottomMargin = dp(20);
        page.addView(intro, introParams);

        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setPadding(dp(18), dp(20), dp(18), dp(20));
        card.setBackground(rounded(Color.WHITE, Color.rgb(219, 232, 231), 20));
        page.addView(card, matchWrap());

        TextView heading = text("اتصال به سرور DABERIA", 18, DARK, true);
        card.addView(heading, matchWrap());

        TextView serverLabel = text("نشانی سرور (HTTPS)", 13, INK, true);
        LinearLayout.LayoutParams labelParams = matchWrap();
        labelParams.topMargin = dp(20);
        card.addView(serverLabel, labelParams);

        serverInput = new EditText(this);
        serverInput.setSingleLine(true);
        serverInput.setTextDirection(View.TEXT_DIRECTION_LTR);
        serverInput.setTextAlignment(View.TEXT_ALIGNMENT_VIEW_START);
        serverInput.setHint("https://192.168.1.20");
        serverInput.setTextSize(15);
        serverInput.setInputType(android.text.InputType.TYPE_CLASS_TEXT
                | android.text.InputType.TYPE_TEXT_VARIATION_URI);
        serverInput.setPadding(dp(14), dp(13), dp(14), dp(13));
        serverInput.setBackground(rounded(Color.rgb(249, 252, 252), Color.rgb(202, 220, 218), 12));
        if (!serverOrigin.isEmpty() && !localServerActive) serverInput.setText(serverOrigin);
        LinearLayout.LayoutParams inputParams = matchWrap();
        inputParams.topMargin = dp(8);
        card.addView(serverInput, inputParams);

        TextView hint = text("نشانی HTTPS می‌تواند متعلق به رایانه شخصی، سرور خصوصی، فضای ابری یا سرور سازمان باشد. میزبان باید روشن و از شبکه گوشی قابل دسترسی باشد.", 12, MUTED, false);
        hint.setLineSpacing(dp(3), 1.0f);
        LinearLayout.LayoutParams hintParams = matchWrap();
        hintParams.topMargin = dp(8);
        card.addView(hint, hintParams);

        Button certificateButton = actionButton("۱) نصب گواهی ریشه سرور (.crt)", false);
        LinearLayout.LayoutParams certParams = matchWrap();
        certParams.topMargin = dp(18);
        card.addView(certificateButton, certParams);
        certificateButton.setOnClickListener(v -> chooseServerCertificate());

        TextView certificateHint = text("فقط گواهی ریشه عمومی سرور را از مالک یا مدیر همان میزبان بگیرید؛ فایل کلید خصوصی را هرگز دریافت یا نصب نکنید.", 11, MUTED, false);
        certificateHint.setLineSpacing(dp(3), 1.0f);
        LinearLayout.LayoutParams certHintParams = matchWrap();
        certHintParams.topMargin = dp(7);
        card.addView(certificateHint, certHintParams);

        progressBar = new ProgressBar(this);
        progressBar.setVisibility(View.GONE);
        LinearLayout.LayoutParams progressParams = matchWrap();
        progressParams.topMargin = dp(14);
        card.addView(progressBar, progressParams);

        statusView = text("نشانی سرور DABERIA را وارد کنید؛ در صورت استفاده از گواهی خصوصی، گواهی ریشه عمومی همان سرور را نصب کنید.", 12, MUTED, false);
        statusView.setLineSpacing(dp(3), 1.0f);
        LinearLayout.LayoutParams statusParams = matchWrap();
        statusParams.topMargin = dp(10);
        card.addView(statusView, statusParams);

        connectButton = actionButton("۲) بررسی اتصال و ورود به DABERIA", true);
        LinearLayout.LayoutParams connectParams = matchWrap();
        connectParams.topMargin = dp(18);
        card.addView(connectButton, connectParams);
        connectButton.setOnClickListener(v -> verifyAndConnect());

        localServerButton = actionButton("ایجاد فضای شخصی روی همین گوشی", false);
        LinearLayout.LayoutParams localServerParams = matchWrap();
        localServerParams.topMargin = dp(10);
        card.addView(localServerButton, localServerParams);
        localServerButton.setOnClickListener(v -> startLocalPersonalServer(false));

        TextView localServerHint = text("در حالت شخصی، اطلاعات در حافظه داخلی همین گوشی ذخیره می‌شود و فقط از داخل همین برنامه در دسترس است؛ این میزبان برای دستگاه‌های دیگر شبکه باز نمی‌شود.", 11, MUTED, false);
        localServerHint.setLineSpacing(dp(3), 1.0f);
        LinearLayout.LayoutParams localHintParams = matchWrap();
        localHintParams.topMargin = dp(7);
        card.addView(localServerHint, localHintParams);

        if (!serverOrigin.isEmpty() && !localServerActive && !force) {
            TextView saved = text("نشانی قبلی ذخیره شده است؛ برای ورود دوباره اتصال را بررسی کنید.", 11, MUTED, false);
            saved.setGravity(Gravity.CENTER);
            LinearLayout.LayoutParams savedParams = matchWrap();
            savedParams.topMargin = dp(16);
            page.addView(saved, savedParams);
        }

        TextView footer = text("اتصال به میزبان‌های دیگر فقط با HTTPS معتبر انجام می‌شود. حالت شخصی گوشی، سرور را فقط برای همین دستگاه و تا زمان فعال‌بودن برنامه اجرا می‌کند.", 11, MUTED, false);
        footer.setGravity(Gravity.CENTER);
        footer.setLineSpacing(dp(3), 1.0f);
        LinearLayout.LayoutParams footerParams = matchWrap();
        footerParams.topMargin = dp(18);
        page.addView(footer, footerParams);

        setContentView(scroll);
    }

    private LinearLayout.LayoutParams matchWrap() {
        return new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT,
                LinearLayout.LayoutParams.WRAP_CONTENT);
    }

    private void chooseServerCertificate() {
        Intent picker = new Intent(Intent.ACTION_OPEN_DOCUMENT);
        picker.addCategory(Intent.CATEGORY_OPENABLE);
        picker.setType("*/*");
        picker.putExtra(Intent.EXTRA_MIME_TYPES, new String[]{
                "application/x-x509-ca-cert", "application/pkix-cert",
                "application/x-pem-file", "application/octet-stream", "text/plain"
        });
        try {
            startActivityForResult(picker, REQ_CERTIFICATE);
        } catch (ActivityNotFoundException ex) {
            setStatus("مدیریت فایل در گوشی پیدا نشد. فایل root.crt را از تنظیمات امنیتی Android نصب کنید.", Color.rgb(160, 76, 20));
        }
    }

    private void installCertificate(Uri uri) {
        try (InputStream input = getContentResolver().openInputStream(uri)) {
            if (input == null) throw new IllegalArgumentException("فایل گواهی قابل خواندن نیست.");
            ByteArrayOutputStream buffer = new ByteArrayOutputStream();
            byte[] chunk = new byte[4096];
            int count;
            while ((count = input.read(chunk)) != -1) {
                if (buffer.size() + count > 256 * 1024) {
                    throw new IllegalArgumentException("فایل گواهی بیش از اندازه بزرگ است.");
                }
                buffer.write(chunk, 0, count);
            }
            byte[] certificateBytes = buffer.toByteArray();
            X509Certificate certificate = (X509Certificate) CertificateFactory
                    .getInstance("X.509").generateCertificate(new java.io.ByteArrayInputStream(certificateBytes));
            certificate.checkValidity();
            if (certificate.getBasicConstraints() < 0
                    || !certificate.getSubjectX500Principal().equals(certificate.getIssuerX500Principal())) {
                throw new IllegalArgumentException("این فایل گواهی ریشه خودامضا (CA) نیست؛ گواهی ریشه عمومی سرور را انتخاب کنید.");
            }
            certificate.verify(certificate.getPublicKey());
            byte[] encodedCertificate = certificate.getEncoded();
            String fingerprint = sha256Fingerprint(encodedCertificate);
            String message = "صادرکننده: " + certificate.getSubjectX500Principal()
                    + "\n\nاثر انگشت SHA-256:\n" + fingerprint
                    + "\n\nاثر انگشت را با مالک یا مدیر همان سرور تطبیق دهید. فقط در صورت تطابق، نصب را ادامه دهید.";
            new AlertDialog.Builder(this)
                    .setTitle("تأیید گواهی ریشه سرور")
                    .setMessage(message)
                    .setNegativeButton("لغو", (dialog, which) -> dialog.dismiss())
                    .setPositiveButton("تأیید و نصب", (dialog, which) -> {
                        Intent installIntent = KeyChain.createInstallIntent();
                        installIntent.putExtra(KeyChain.EXTRA_CERTIFICATE, encodedCertificate);
                        installIntent.putExtra(KeyChain.EXTRA_NAME, "DABERIA Server Root CA");
                        startActivityForResult(installIntent, REQ_INSTALL_CERTIFICATE);
                    })
                    .show();
        } catch (Exception ex) {
            setStatus("نصب گواهی انجام نشد: " + safeMessage(ex), Color.rgb(160, 76, 20));
        }
    }

    private String sha256Fingerprint(byte[] certificateBytes) throws Exception {
        byte[] digest = MessageDigest.getInstance("SHA-256").digest(certificateBytes);
        StringBuilder result = new StringBuilder();
        for (int i = 0; i < digest.length; i++) {
            if (i > 0) result.append(':');
            result.append(String.format(Locale.ROOT, "%02X", digest[i] & 0xff));
        }
        return result.toString();
    }

    private String safeMessage(Exception ex) {
        String message = ex.getMessage();
        return message == null || message.trim().isEmpty() ? "فایل انتخاب‌شده معتبر نیست." : message;
    }

    private void verifyAndConnect() {
        final String candidate;
        try {
            candidate = ServerAddress.normalize(serverInput.getText().toString());
        } catch (IllegalArgumentException ex) {
            setStatus(ex.getMessage(), Color.rgb(160, 76, 20));
            return;
        }

        connectButton.setEnabled(false);
        progressBar.setVisibility(View.VISIBLE);
        setStatus("در حال بررسی HTTPS و سلامت سرویس DABERIA...", MUTED);

        new Thread(() -> {
            HttpURLConnection connection = null;
            try {
                URL healthUrl = new URL(candidate + "/healthz");
                connection = (HttpURLConnection) healthUrl.openConnection();
                connection.setRequestMethod("GET");
                connection.setConnectTimeout(9000);
                connection.setReadTimeout(9000);
                connection.setInstanceFollowRedirects(false);
                connection.setRequestProperty("Accept", "application/json");
                int status = connection.getResponseCode();
                if (status != 200) throw new IllegalStateException("سرور پاسخ معتبر نداد (HTTP " + status + ").");
                ByteArrayOutputStream data = new ByteArrayOutputStream();
                try (InputStream input = connection.getInputStream()) {
                    byte[] bytes = new byte[2048];
                    int read;
                    while ((read = input.read(bytes)) != -1 && data.size() < 64 * 1024) data.write(bytes, 0, read);
                }
                JSONObject health = new JSONObject(data.toString("UTF-8"));
                if (!health.optBoolean("ok", false)
                        || !"daberia".equals(health.optString("service"))
                        ) {
                    throw new IllegalStateException("این نشانی پاسخ سلامت معتبر از سرویس DABERIA ارائه نمی‌کند.");
                }
                getPreferences(Context.MODE_PRIVATE).edit()
                        .putString(PREF_SERVER, candidate)
                        .putBoolean(PREF_LOCAL_MODE, false)
                        .apply();
                if (localServerActive) {
                    localServerActive = false;
                    stopLocalPersonalServerAsync();
                }
                runOnUiThread(() -> {
                    progressBar.setVisibility(View.GONE);
                    connectButton.setEnabled(true);
                    serverOrigin = candidate;
                    openWorkspace(candidate);
                });
            } catch (javax.net.ssl.SSLException ex) {
                runOnUiThread(() -> {
                    progressBar.setVisibility(View.GONE);
                    connectButton.setEnabled(true);
                    setStatus("اعتبار گواهی TLS تأیید نشد. گواهی ریشه عمومی مربوط به همین سرور را دریافت و نصب کنید؛ اتصال ناامن پذیرفته نمی‌شود.", Color.rgb(160, 76, 20));
                });
            } catch (Exception ex) {
                String message = safeMessage(ex);
                runOnUiThread(() -> {
                    progressBar.setVisibility(View.GONE);
                    connectButton.setEnabled(true);
                    setStatus("اتصال برقرار نشد: " + message + " میزبان باید روشن باشد و از شبکه گوشی قابل دسترسی باشد.", Color.rgb(160, 76, 20));
                });
            } finally {
                if (connection != null) connection.disconnect();
            }
        }, "daberia-connection-check").start();
    }

    private void setStatus(String message, int color) {
        if (statusView != null) {
            statusView.setText(message);
            statusView.setTextColor(color);
        }
    }

    private void copyBundledPersonalServer(File destination) throws Exception {
        File temporary = new File(destination.getParentFile(), destination.getName() + ".tmp");
        try (ByteArrayOutputStream encoded = new ByteArrayOutputStream()) {
            byte[] buffer = new byte[8192];
            for (int part = 0; part < 55; part++) {
                String assetName = String.format(Locale.ROOT, "daberia-personal-%02d.b64", part);
                try (InputStream input = getAssets().open(assetName)) {
                    int count;
                    while ((count = input.read(buffer)) != -1) encoded.write(buffer, 0, count);
                }
            }
            byte[] archive = Base64.decode(encoded.toByteArray(), Base64.DEFAULT);
            if (archive.length < 100_000) {
                throw new IllegalStateException("بسته داخلی سرور شخصی ناقص است.");
            }
            try (FileOutputStream output = new FileOutputStream(temporary)) {
                output.write(archive);
                output.getFD().sync();
            }
        }
        if (destination.exists() && !destination.delete()) {
            throw new IllegalStateException("بسته قبلی سرور شخصی جایگزین نشد.");
        }
        if (!temporary.renameTo(destination)) {
            temporary.delete();
            throw new IllegalStateException("ذخیره بسته سرور شخصی ممکن نشد.");
        }
    }

    private void startLocalPersonalServer(boolean restoring) {
        if (localServerStarting) return;
        localServerStarting = true;
        if (!restoring) {
            if (progressBar != null) progressBar.setVisibility(View.VISIBLE);
            if (connectButton != null) connectButton.setEnabled(false);
            if (localServerButton != null) localServerButton.setEnabled(false);
            setStatus("در حال آماده‌سازی سرور شخصی و پایگاه داده روی همین گوشی...", MUTED);
        }

        new Thread(() -> {
            try {
                if (!Python.isStarted()) {
                    Python.start(new AndroidPlatform(getApplicationContext()));
                }
                File bundle = new File(getFilesDir(), "daberia-personal.zip");
                copyBundledPersonalServer(bundle);
                File serverRoot = new File(getFilesDir(), "daberia-personal-server");
                File dataRoot = new File(getFilesDir(), "daberia-personal-data");
                File supportRoot = new File(getFilesDir(), "daberia-personal-support");
                PyObject bridge = Python.getInstance().getModule("daberia_android_host");
                int port = bridge.callAttr("start_local_server",
                        bundle.getAbsolutePath(),
                        serverRoot.getAbsolutePath(),
                        dataRoot.getAbsolutePath(),
                        supportRoot.getAbsolutePath()).toInt();
                String origin = "http://127.0.0.1:" + port;
                getPreferences(Context.MODE_PRIVATE).edit()
                        .putString(PREF_SERVER, origin)
                        .putBoolean(PREF_LOCAL_MODE, true)
                        .apply();
                runOnUiThread(() -> {
                    localServerActive = true;
                    localServerStarting = false;
                    openWorkspace(origin);
                });
            } catch (Exception ex) {
                String message = safeMessage(ex);
                runOnUiThread(() -> {
                    localServerStarting = false;
                    localServerActive = false;
                    if (progressBar != null) progressBar.setVisibility(View.GONE);
                    if (connectButton != null) connectButton.setEnabled(true);
                    if (localServerButton != null) localServerButton.setEnabled(true);
                    setStatus("راه‌اندازی سرور شخصی ممکن نشد: " + message, Color.rgb(160, 76, 20));
                    if (restoring) {
                        serverOrigin = "";
                        getPreferences(Context.MODE_PRIVATE).edit()
                                .remove(PREF_SERVER).putBoolean(PREF_LOCAL_MODE, false).apply();
                        showSetupScreen(true);
                    }
                });
            }
        }, "daberia-personal-server-start").start();
    }

    private void stopLocalPersonalServerAsync() {
        if (!Python.isStarted()) return;
        new Thread(() -> {
            try {
                Python.getInstance().getModule("daberia_android_host").callAttr("stop_local_server");
            } catch (Exception ignored) {
                // The Python process may already be stopping or Android may be reclaiming it.
            }
        }, "daberia-personal-server-stop").start();
    }

    private boolean isServerUrl(Uri uri) {
        if (uri == null || serverOrigin == null || serverOrigin.isEmpty()) return false;
        try {
            URI base = URI.create(serverOrigin);
            String targetScheme = uri.getScheme();
            String targetHost = uri.getHost();
            if (targetScheme == null || targetHost == null
                    || !targetScheme.equalsIgnoreCase(base.getScheme())
                    || !targetHost.equalsIgnoreCase(base.getHost())
                    || effectivePort(uri) != effectivePort(base)) {
                return false;
            }
            if ("https".equalsIgnoreCase(targetScheme)) return true;
            return "http".equalsIgnoreCase(targetScheme)
                    && localServerActive
                    && ("127.0.0.1".equals(targetHost) || "::1".equals(targetHost));
        } catch (Exception ignored) {
            return false;
        }
    }

    private int effectivePort(URI uri) {
        if (uri.getPort() != -1) return uri.getPort();
        return "http".equalsIgnoreCase(uri.getScheme()) ? 80 : 443;
    }

    private int effectivePort(Uri uri) {
        if (uri.getPort() != -1) return uri.getPort();
        return "http".equalsIgnoreCase(uri.getScheme()) ? 80 : 443;
    }

    private void openWorkspace(String origin) {
        serverOrigin = origin;
        LinearLayout container = new LinearLayout(this);
        container.setOrientation(LinearLayout.VERTICAL);
        container.setBackgroundColor(Color.WHITE);
        applySystemInsets(container);

        LinearLayout toolbar = new LinearLayout(this);
        toolbar.setGravity(Gravity.CENTER_VERTICAL);
        toolbar.setPadding(dp(14), 0, dp(8), 0);
        toolbar.setBackgroundColor(TEAL);
        TextView title = text("DABERIA Connect", 16, Color.WHITE, true);
        title.setGravity(Gravity.CENTER_VERTICAL | Gravity.START);
        title.setTextDirection(View.TEXT_DIRECTION_LTR);
        toolbar.addView(title, new LinearLayout.LayoutParams(0, dp(52), 1));
        Button changeServer = new Button(this);
        changeServer.setText("تغییر سرور");
        changeServer.setAllCaps(false);
        changeServer.setTextSize(12);
        changeServer.setTextColor(Color.WHITE);
        changeServer.setBackgroundColor(Color.TRANSPARENT);
        toolbar.addView(changeServer, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.WRAP_CONTENT, dp(52)));
        changeServer.setOnClickListener(v -> {
            if (localServerActive) {
                localServerActive = false;
                serverOrigin = "";
                getPreferences(Context.MODE_PRIVATE).edit()
                        .remove(PREF_SERVER).putBoolean(PREF_LOCAL_MODE, false).apply();
                stopLocalPersonalServerAsync();
            }
            showSetupScreen(true);
        });
        container.addView(toolbar, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, dp(52)));

        webView = new WebView(this);
        WebSettings settings = webView.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setDatabaseEnabled(false);
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(false);
        settings.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        settings.setJavaScriptCanOpenWindowsAutomatically(false);
        settings.setSupportMultipleWindows(false);
        settings.setSafeBrowsingEnabled(true);

        CookieManager cookies = CookieManager.getInstance();
        cookies.setAcceptCookie(true);
        cookies.setAcceptThirdPartyCookies(webView, false);

        webView.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                return routeNavigation(request.getUrl());
            }

            @Override
            public boolean shouldOverrideUrlLoading(WebView view, String url) {
                return routeNavigation(Uri.parse(url));
            }

            private boolean routeNavigation(Uri uri) {
                if (isServerUrl(uri)) return false;
                String scheme = uri.getScheme() == null ? "" : uri.getScheme().toLowerCase(Locale.ROOT);
                if ("mailto".equals(scheme) || "tel".equals(scheme)) {
                    try { startActivity(new Intent(Intent.ACTION_VIEW, uri)); }
                    catch (ActivityNotFoundException ignored) { }
                    return true;
                }
                if ("https".equals(scheme)) {
                    try { startActivity(new Intent(Intent.ACTION_VIEW, uri)); }
                    catch (ActivityNotFoundException ignored) { }
                    return true;
                }
                return true;
            }

            @Override
            public void onReceivedSslError(WebView view, SslErrorHandler handler, SslError error) {
                handler.cancel();
                Toast.makeText(MainActivity.this,
                        "گواهی امن سرور تأیید نشد؛ اتصال برای حفاظت از اطلاعات مسدود شد.", Toast.LENGTH_LONG).show();
            }

            @Override
            public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError error) {
                if (request.isForMainFrame()) {
                    Toast.makeText(MainActivity.this,
                            "ارتباط با میزبان قطع شد. روشن بودن سرویس و دسترسی شبکه به نشانی تنظیم‌شده را بررسی کنید.", Toast.LENGTH_LONG).show();
                }
            }
        });

        webView.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> callback,
                                             FileChooserParams params) {
                if (filePathCallback != null) filePathCallback.onReceiveValue(null);
                filePathCallback = callback;
                Intent picker = new Intent(Intent.ACTION_OPEN_DOCUMENT);
                picker.addCategory(Intent.CATEGORY_OPENABLE);
                picker.setType("*/*");
                picker.putExtra(Intent.EXTRA_MIME_TYPES, new String[]{
                        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        "application/vnd.ms-excel", "text/csv", "application/octet-stream"
                });
                picker.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, params.getMode() == FileChooserParams.MODE_OPEN_MULTIPLE);
                try {
                    startActivityForResult(picker, REQ_WEB_FILE);
                    return true;
                } catch (ActivityNotFoundException ex) {
                    filePathCallback = null;
                    Toast.makeText(MainActivity.this, "انتخاب‌گر فایل در گوشی در دسترس نیست.", Toast.LENGTH_LONG).show();
                    return false;
                }
            }
        });

        webView.setDownloadListener((url, userAgent, contentDisposition, mimeType, contentLength) -> {
            Uri downloadUri = Uri.parse(url);
            if (!isServerUrl(downloadUri)) {
                Toast.makeText(this, "دانلود از نشانی خارج از سرور تنظیم‌شده مجاز نیست.", Toast.LENGTH_LONG).show();
                return;
            }
            PendingDownload request = new PendingDownload(url, userAgent, contentDisposition, mimeType);
            if (Build.VERSION.SDK_INT <= 28
                    && checkSelfPermission(Manifest.permission.WRITE_EXTERNAL_STORAGE) != PackageManager.PERMISSION_GRANTED) {
                pendingDownload = request;
                requestPermissions(new String[]{Manifest.permission.WRITE_EXTERNAL_STORAGE}, REQ_WRITE_STORAGE);
                return;
            }
            enqueueDownload(request);
        });

        container.addView(webView, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, 0, 1));
        setContentView(container);
        webView.loadUrl(origin + "/");
    }


    private void enqueueDownload(PendingDownload download) {
        try {
            Uri downloadUri = Uri.parse(download.url);
            if (!isServerUrl(downloadUri)) {
                Toast.makeText(this, "دانلود از نشانی خارج از سرور تنظیم‌شده مجاز نیست.", Toast.LENGTH_LONG).show();
                return;
            }
            String fileName = URLUtil.guessFileName(
                    download.url, download.contentDisposition, download.mimeType);
            DownloadManager.Request request = new DownloadManager.Request(downloadUri);
            request.setTitle(fileName);
            request.setDescription("دریافت خروجی از DABERIA");
            request.setMimeType(download.mimeType);
            request.setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED);
            request.setAllowedOverMetered(true);
            request.setAllowedOverRoaming(false);
            String cookie = CookieManager.getInstance().getCookie(download.url);
            if (cookie != null) request.addRequestHeader("Cookie", cookie);
            if (download.userAgent != null) request.addRequestHeader("User-Agent", download.userAgent);
            request.setDestinationInExternalPublicDir(Environment.DIRECTORY_DOWNLOADS, fileName);
            DownloadManager manager = (DownloadManager) getSystemService(DOWNLOAD_SERVICE);
            if (manager == null) throw new IllegalStateException("مدیر دانلود Android در دسترس نیست.");
            manager.enqueue(request);
            Toast.makeText(this, "دانلود در پوشه Download آغاز شد.", Toast.LENGTH_SHORT).show();
        } catch (Exception ex) {
            Toast.makeText(this, "شروع دانلود ممکن نشد: " + safeMessage(ex), Toast.LENGTH_LONG).show();
        }
    }

    @Override
    public void onRequestPermissionsResult(int requestCode, String[] permissions, int[] grantResults) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults);
        if (requestCode == REQ_WRITE_STORAGE) {
            PendingDownload request = pendingDownload;
            pendingDownload = null;
            if (request != null && grantResults.length > 0
                    && grantResults[0] == PackageManager.PERMISSION_GRANTED) {
                enqueueDownload(request);
            } else {
                Toast.makeText(this, "برای ذخیره فایل در پوشه Download باید مجوز ذخیره‌سازی را بدهید.",
                        Toast.LENGTH_LONG).show();
            }
        }
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode == REQ_CERTIFICATE) {
            if (resultCode == RESULT_OK && data != null && data.getData() != null) {
                installCertificate(data.getData());
            }
        } else if (requestCode == REQ_INSTALL_CERTIFICATE) {
            if (statusView != null) {
                setStatus("به تنظیمات امنیتی گوشی بازگشتید. اگر نصب گواهی را تأیید کردید، اکنون اتصال را بررسی کنید.", TEAL);
            }
        } else if (requestCode == REQ_WEB_FILE) {
            if (filePathCallback != null) {
                Uri[] results = WebChromeClient.FileChooserParams.parseResult(resultCode, data);
                filePathCallback.onReceiveValue(results);
                filePathCallback = null;
            }
        }
    }

    private void handleBack() {
        if (webView != null && webView.canGoBack()) {
            webView.goBack();
        } else if (webView != null) {
            showSetupScreen(true);
        } else {
            finish();
        }
    }

    @Override
    @SuppressWarnings("deprecation")
    public void onBackPressed() {
        if (Build.VERSION.SDK_INT < 33) handleBack();
        else super.onBackPressed();
    }

    @Override
    protected void onDestroy() {
        if (Build.VERSION.SDK_INT >= 33 && backCallback != null) {
            getOnBackInvokedDispatcher().unregisterOnBackInvokedCallback(backCallback);
            backCallback = null;
        }
        if (filePathCallback != null) {
            filePathCallback.onReceiveValue(null);
            filePathCallback = null;
        }
        if (webView != null) {
            webView.stopLoading();
            webView.setWebChromeClient(null);
            webView.setWebViewClient(null);
            webView.destroy();
            webView = null;
        }
        if (localServerActive) {
            localServerActive = false;
            stopLocalPersonalServerAsync();
        }
        super.onDestroy();
    }
}
