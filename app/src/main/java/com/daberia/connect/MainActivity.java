package com.daberia.connect;

import android.app.Activity;
import android.app.AlertDialog;
import android.app.PrintManager;
import android.content.Intent;
import android.content.SharedPreferences;
import android.database.Cursor;
import android.database.sqlite.SQLiteDatabase;
import android.graphics.Color;
import android.net.Uri;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.print.PrintAttributes;
import android.print.PrintDocumentAdapter;
import android.util.Base64;
import android.util.Log;
import android.view.Gravity;
import android.view.View;
import android.webkit.CookieManager;
import android.webkit.DownloadListener;
import android.webkit.JavascriptInterface;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.TextView;
import android.widget.Toast;

import com.chaquo.python.PyObject;
import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.time.LocalDate;
import java.time.ZoneId;
import java.util.Arrays;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * DABERIA Android: hosts the original Windows application UI and Python/SQLite engine locally.
 * The HTTP service is bound to 127.0.0.1 only and is never exposed to the LAN or internet.
 */
public class MainActivity extends Activity {
    private static final String TAG = "DABERIA";
    private static final String BASE_URL = "http://127.0.0.1:8765";
    private static final int PICK_IMPORT = 5101;
    private static final int PICK_EXPORT = 5102;

    private final ExecutorService startupExecutor = Executors.newSingleThreadExecutor();
    private final Handler mainHandler = new Handler(Looper.getMainLooper());
    private WebView webView;
    private FrameLayout rootLayout;
    private LinearLayout loadingPanel;
    private TextView loadingText;
    private ProgressBar progressBar;
    private ValueCallback<Uri[]> pendingFileCallback;
    private byte[] pendingSaveBytes;
    private String pendingSaveName = "DABERIA-export";
    private String pendingSaveMime = "application/octet-stream";
    private WebView printWebView;

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        getWindow().setStatusBarColor(Color.rgb(18, 35, 44));
        getWindow().setNavigationBarColor(Color.rgb(10, 23, 31));
        buildLayout();
        configureWebView();
        startLocalApplication();
    }

    private int dp(float value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }

    private void buildLayout() {
        rootLayout = new FrameLayout(this);
        rootLayout.setBackgroundColor(Color.rgb(12, 19, 27));

        webView = new WebView(this);
        webView.setBackgroundColor(Color.rgb(18, 22, 27));
        rootLayout.addView(webView, new FrameLayout.LayoutParams(-1, -1));

        loadingPanel = new LinearLayout(this);
        loadingPanel.setOrientation(LinearLayout.VERTICAL);
        loadingPanel.setGravity(Gravity.CENTER);
        loadingPanel.setPadding(dp(28), dp(28), dp(28), dp(28));
        loadingPanel.setBackgroundColor(Color.rgb(12, 19, 27));

        TextView title = new TextView(this);
        title.setText("دبیریا");
        title.setTextColor(Color.WHITE);
        title.setTextSize(27);
        title.setTypeface(android.graphics.Typeface.DEFAULT, android.graphics.Typeface.BOLD);
        title.setGravity(Gravity.CENTER);
        loadingPanel.addView(title, new LinearLayout.LayoutParams(-1, -2));

        progressBar = new ProgressBar(this);
        LinearLayout.LayoutParams progressParams = new LinearLayout.LayoutParams(dp(54), dp(54));
        progressParams.topMargin = dp(26);
        loadingPanel.addView(progressBar, progressParams);

        loadingText = new TextView(this);
        loadingText.setText("در حال آماده‌سازی موتور آفلاین و گزارش‌های مدیریتی...");
        loadingText.setTextColor(Color.rgb(193, 205, 215));
        loadingText.setTextSize(14);
        loadingText.setGravity(Gravity.CENTER);
        loadingText.setLineSpacing(dp(5), 1f);
        LinearLayout.LayoutParams textParams = new LinearLayout.LayoutParams(-1, -2);
        textParams.topMargin = dp(22);
        loadingPanel.addView(loadingText, textParams);

        rootLayout.addView(loadingPanel, new FrameLayout.LayoutParams(-1, -1));
        setContentView(rootLayout);
    }

    @SuppressWarnings("SetJavaScriptEnabled")
    private void configureWebView() {
        WebSettings settings = webView.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setDatabaseEnabled(true);
        settings.setAllowFileAccess(true); // Required for Android's document picker integration.
        settings.setAllowContentAccess(true);
        settings.setJavaScriptCanOpenWindowsAutomatically(true);
        settings.setSupportMultipleWindows(false);
        settings.setLoadWithOverviewMode(true);
        settings.setUseWideViewPort(true);
        settings.setBuiltInZoomControls(true);
        settings.setDisplayZoomControls(false);
        settings.setTextZoom(100);
        settings.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        settings.setMediaPlaybackRequiresUserGesture(true);

        CookieManager cookies = CookieManager.getInstance();
        cookies.setAcceptCookie(true);
        CookieManager.setAcceptThirdPartyCookies(webView, false);

        webView.addJavascriptInterface(new DaberiaBridge(), "DABERIA_MOBILE");
        webView.setWebViewClient(new WebViewClient() {
            @Override public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                return !isLocalUrl(request.getUrl().toString());
            }

            @Override public boolean shouldOverrideUrlLoading(WebView view, String url) {
                return !isLocalUrl(url);
            }

            @Override public void onPageFinished(WebView view, String url) {
                super.onPageFinished(view, url);
                installMobileBrowserHooks();
                loadingPanel.setVisibility(View.GONE);
                webView.setVisibility(View.VISIBLE);
            }

            @Override public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError error) {
                super.onReceivedError(view, request, error);
                if (request != null && request.isForMainFrame()) {
                    showStartupError("ارتباط داخلی برنامه قطع شد. اتصال دوباره را بزنید.\n" + error.getDescription());
                }
            }
        });

        webView.setWebChromeClient(new WebChromeClient() {
            @Override public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> callback,
                                                       FileChooserParams params) {
                if (pendingFileCallback != null) pendingFileCallback.onReceiveValue(null);
                pendingFileCallback = callback;
                Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT);
                intent.addCategory(Intent.CATEGORY_OPENABLE);
                intent.setType("*/*");
                intent.putExtra(Intent.EXTRA_MIME_TYPES, new String[]{
                        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        "application/vnd.ms-excel", "application/json", "text/csv", "text/plain"
                });
                intent.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, false);
                try {
                    startActivityForResult(intent, PICK_IMPORT);
                } catch (Exception ex) {
                    pendingFileCallback = null;
                    Toast.makeText(MainActivity.this, "انتخاب فایل در این گوشی در دسترس نیست.", Toast.LENGTH_LONG).show();
                    return false;
                }
                return true;
            }

            @Override public boolean onConsoleMessage(android.webkit.ConsoleMessage message) {
                Log.d(TAG, "WebView: " + message.message() + " (" + message.sourceId() + ":" + message.lineNumber() + ")");
                return true;
            }
        });

        webView.setDownloadListener(new DownloadListener() {
            @Override public void onDownloadStart(String url, String userAgent, String contentDisposition,
                                                  String mimeType, long contentLength) {
                downloadLocalFile(url, contentDisposition, mimeType);
            }
        });
        webView.setVisibility(View.INVISIBLE);
    }

    private boolean isLocalUrl(String value) {
        try {
            Uri uri = Uri.parse(value);
            return "http".equalsIgnoreCase(uri.getScheme())
                    && "127.0.0.1".equals(uri.getHost())
                    && uri.getPort() == 8765;
        } catch (Exception ignored) {
            return false;
        }
    }

    private void installMobileBrowserHooks() {
        String js = "(function(){try{" +
                "if(window.DABERIA_MOBILE){" +
                "window.print=function(){window.DABERIA_MOBILE.printPage();};" +
                "window.open=function(){var html='';return {document:{open:function(){html='';},write:function(s){html+=String(s||'');},close:function(){window.DABERIA_MOBILE.printHtml(html);}},close:function(){}};};" +
                "var dlg=document.getElementById('avdenStorageDialog');if(dlg){dlg.style.display='none';}" +
                "}" +
                "}catch(e){console.log('mobile bridge init',e);}})();";
        webView.evaluateJavascript(js, null);
    }

    private void startLocalApplication() {
        loadingPanel.setVisibility(View.VISIBLE);
        loadingText.setText("در حال آماده‌سازی موتور آفلاین و گزارش‌های مدیریتی...");
        startupExecutor.execute(() -> {
            try {
                File siteDir = new File(getFilesDir(), "daberia_site");
                File dataDir = new File(getFilesDir(), "daberia_data");
                dataDir.mkdirs();
                prepareSiteFiles(siteDir);
                prepareLegacyMigration(dataDir);

                if (!Python.isStarted()) {
                    Python.start(new AndroidPlatform(getApplicationContext()));
                }
                PyObject module = Python.getInstance().getModule("daberia_mobile");
                module.callAttr("start_server", siteDir.getAbsolutePath(), dataDir.getAbsolutePath(), 8765);

                boolean ready = false;
                String lastError = "";
                for (int attempt = 0; attempt < 40; attempt++) {
                    try {
                        HttpURLConnection connection = (HttpURLConnection) new URL(BASE_URL + "/_mobile_health").openConnection();
                        connection.setConnectTimeout(1200);
                        connection.setReadTimeout(1200);
                        connection.setRequestMethod("GET");
                        int code = connection.getResponseCode();
                        if (code == 200) { ready = true; connection.disconnect(); break; }
                        lastError = "HTTP " + code;
                        connection.disconnect();
                    } catch (Exception ex) {
                        lastError = ex.getMessage() == null ? ex.toString() : ex.getMessage();
                    }
                    Thread.sleep(400);
                }
                if (!ready) throw new IllegalStateException("موتور محلی آماده نشد: " + lastError);

                mainHandler.post(() -> {
                    CookieManager.getInstance().flush();
                    webView.loadUrl(BASE_URL + "/dashboard");
                });
            } catch (Exception ex) {
                Log.e(TAG, "DABERIA startup failed", ex);
                mainHandler.post(() -> showStartupError("راه‌اندازی برنامه کامل نشد.\n" + safeMessage(ex)));
            }
        });
    }

    private String safeMessage(Throwable error) {
        String message = error.getMessage();
        if (message == null || message.trim().isEmpty()) message = error.getClass().getSimpleName();
        return message.length() > 900 ? message.substring(0, 900) : message;
    }

    private void showStartupError(String message) {
        loadingPanel.setVisibility(View.VISIBLE);
        progressBar.setVisibility(View.GONE);
        loadingText.setText(message + "\n\nبرای تلاش دوباره، دکمه زیر را بزنید.");
        loadingText.setTextColor(Color.rgb(255, 205, 175));
        TextView retry = new TextView(this);
        retry.setText("تلاش دوباره");
        retry.setTextColor(Color.WHITE);
        retry.setTextSize(15);
        retry.setGravity(Gravity.CENTER);
        retry.setPadding(dp(26), dp(12), dp(26), dp(12));
        retry.setBackgroundColor(Color.rgb(15, 118, 110));
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-2, -2);
        params.topMargin = dp(18);
        loadingPanel.addView(retry, params);
        retry.setOnClickListener(v -> {
            loadingPanel.removeView(retry);
            progressBar.setVisibility(View.VISIBLE);
            loadingText.setTextColor(Color.rgb(193, 205, 215));
            startLocalApplication();
        });
    }

    private void prepareSiteFiles(File siteDir) throws Exception {
        SharedPreferences preferences = getSharedPreferences("daberia_mobile", MODE_PRIVATE);
        int copiedVersion = preferences.getInt("site_assets_version", -1);
        File dashboard = new File(siteDir, "dashboard.html");
        if (copiedVersion == BuildConfig.VERSION_CODE && dashboard.isFile()) return;
        deleteTree(siteDir);
        siteDir.mkdirs();
        copyAssetTree("daberia_site", siteDir);
        preferences.edit().putInt("site_assets_version", BuildConfig.VERSION_CODE).apply();
    }

    private void copyAssetTree(String assetPath, File output) throws Exception {
        String[] children = getAssets().list(assetPath);
        if (children != null && children.length > 0) {
            if (!output.exists() && !output.mkdirs()) throw new IllegalStateException("ساخت پوشه برنامه ناموفق بود.");
            for (String child : children) copyAssetTree(assetPath + "/" + child, new File(output, child));
            return;
        }
        File parent = output.getParentFile();
        if (parent != null) parent.mkdirs();
        try (InputStream input = getAssets().open(assetPath); OutputStream target = new FileOutputStream(output)) {
            byte[] buffer = new byte[32 * 1024];
            int read;
            while ((read = input.read(buffer)) != -1) target.write(buffer, 0, read);
        }
    }

    private void deleteTree(File file) {
        if (file == null || !file.exists()) return;
        File[] children = file.listFiles();
        if (children != null) for (File child : children) deleteTree(child);
        file.delete();
    }

    /** Converts any records created with the earlier lightweight 1.2.0 app into the 39-column Windows schema. */
    private void prepareLegacyMigration(File dataDir) {
        try {
            SharedPreferences prefs = getSharedPreferences("daberia_mobile", MODE_PRIVATE);
            if (prefs.getBoolean("legacy_migration_prepared", false)) return;
            File dbFile = getDatabasePath("daberia_local.db");
            if (!dbFile.isFile()) return;
            DatabaseHelper helper = new DatabaseHelper(this);
            SQLiteDatabase db = helper.getReadableDatabase();
            JSONArray rows = new JSONArray();
            try (Cursor cursor = db.rawQuery(
                    "SELECT m.id,m.title,m.equipment_id,m.priority,m.description,m.status,m.created_at,m.updated_at,m.closed_at," +
                            "COALESCE(e.name,''),COALESCE(e.location,''),COALESCE(e.code,'') " +
                            "FROM maintenance m LEFT JOIN equipment e ON e.id=m.equipment_id ORDER BY m.id", null)) {
                while (cursor.moveToNext()) {
                    long id = cursor.getLong(0);
                    String title = cursor.getString(1) == null ? "" : cursor.getString(1);
                    String priority = cursor.getString(3) == null ? "normal" : cursor.getString(3);
                    String description = cursor.getString(4) == null ? "" : cursor.getString(4);
                    String status = cursor.getString(5) == null ? "open" : cursor.getString(5);
                    long created = cursor.getLong(6);
                    long closed = cursor.getLong(8);
                    String equipmentName = cursor.getString(9) == null ? "" : cursor.getString(9);
                    String location = cursor.getString(10) == null ? "" : cursor.getString(10);
                    String equipmentCode = cursor.getString(11) == null ? "" : cursor.getString(11);
                    JalaliDate start = jalaliDate(created);
                    JalaliDate end = jalaliDate(closed > 0 ? closed : created);
                    String[] row = new String[39];
                    Arrays.fill(row, "");
                    row[0] = start.toString();
                    row[2] = "درخواست تعمیرات موبایل";
                    row[3] = "MOB-" + id;
                    row[4] = start.day; row[5] = start.month; row[6] = start.year;
                    row[7] = "ثبت‌شده در نسخه موبایل";
                    row[9] = equipmentName + (equipmentCode.isEmpty() ? "" : " (" + equipmentCode + ")");
                    row[10] = location;
                    String priorityFa = "urgent".equals(priority) ? "فوری" : ("high".equals(priority) ? "مهم" : "عادی");
                    row[11] = (priorityFa + " - " + description).trim();
                    row[12] = start.day; row[13] = start.month; row[14] = start.year;
                    row[19] = title;
                    long durationMinutes = (closed > created) ? Math.max(0, (closed - created) / 60000L) : 0;
                    if (durationMinutes > 0) { row[22] = String.valueOf(durationMinutes); row[23] = String.valueOf(durationMinutes); }
                    if (closed > 0) { row[24] = end.day; row[25] = end.month; row[26] = end.year; }
                    row[28] = "closed".equals(status) ? "بسته‌شده" : ("waiting".equals(status) ? "در انتظار" : ("in_progress".equals(status) ? "در حال انجام" : "جدید"));
                    row[29] = "مهاجرت‌شده از نسخه موبایل";
                    row[33] = start.toString();
                    if (closed > 0) row[35] = end.toString();
                    row[37] = "بررسی نشده";
                    JSONArray cells = new JSONArray();
                    for (String cell : row) cells.put(cell);
                    rows.put(cells);
                }
            }
            if (rows.length() > 0) {
                JSONObject payload = new JSONObject();
                payload.put("rows", rows);
                File migration = new File(dataDir, "legacy_migration.json");
                try (FileOutputStream stream = new FileOutputStream(migration)) {
                    stream.write(payload.toString().getBytes(StandardCharsets.UTF_8));
                    stream.flush();
                }
                prefs.edit().putBoolean("legacy_migration_prepared", true).apply();
                Log.i(TAG, "Prepared migration of " + rows.length() + " previous mobile maintenance records.");
            } else {
                prefs.edit().putBoolean("legacy_migration_prepared", true).apply();
            }
            helper.close();
        } catch (Exception ex) {
            Log.e(TAG, "Could not prepare previous mobile records", ex);
        }
    }

    private JalaliDate jalaliDate(long millis) {
        LocalDate date = Instant.ofEpochMilli(millis).atZone(ZoneId.systemDefault()).toLocalDate();
        int gy = date.getYear(), gm = date.getMonthValue(), gd = date.getDayOfMonth();
        int[] gdm = {0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334};
        int gy2 = (gm > 2) ? gy + 1 : gy;
        int dayNo = 355666 + 365 * gy + (gy2 + 3) / 4 - (gy2 + 99) / 100 + (gy2 + 399) / 400 + gd + gdm[gm - 1];
        int jy = -1595 + 33 * (dayNo / 12053);
        dayNo %= 12053;
        jy += 4 * (dayNo / 1461);
        dayNo %= 1461;
        if (dayNo > 365) { jy += (dayNo - 1) / 365; dayNo = (dayNo - 1) % 365; }
        int jm, jd;
        if (dayNo < 186) { jm = 1 + dayNo / 31; jd = 1 + dayNo % 31; }
        else { jm = 7 + (dayNo - 186) / 30; jd = 1 + (dayNo - 186) % 30; }
        return new JalaliDate(String.valueOf(jy), String.format(java.util.Locale.US, "%02d", jm), String.format(java.util.Locale.US, "%02d", jd));
    }

    private static final class JalaliDate {
        final String year, month, day;
        JalaliDate(String y, String m, String d) { year = y; month = m; day = d; }
        @Override public String toString() { return year + "/" + month + "/" + day; }
    }

    private void downloadLocalFile(String url, String contentDisposition, String mimeType) {
        if (!isLocalUrl(url)) return;
        new Thread(() -> {
            HttpURLConnection connection = null;
            try {
                connection = (HttpURLConnection) new URL(url).openConnection();
                connection.setConnectTimeout(15000);
                connection.setReadTimeout(30000);
                String cookie = CookieManager.getInstance().getCookie(url);
                if (cookie != null) connection.setRequestProperty("Cookie", cookie);
                int code = connection.getResponseCode();
                if (code < 200 || code >= 300) throw new IllegalStateException("خروجی سرور آماده نشد (" + code + ").");
                byte[] bytes;
                try (InputStream input = connection.getInputStream(); ByteArrayOutputStream output = new ByteArrayOutputStream()) {
                    byte[] buffer = new byte[32 * 1024]; int n;
                    while ((n = input.read(buffer)) != -1) output.write(buffer, 0, n);
                    bytes = output.toByteArray();
                }
                String filename = filenameFromDisposition(contentDisposition, url);
                String mime = mimeType == null || mimeType.isEmpty() ? connection.getContentType() : mimeType;
                final byte[] finalBytes = bytes;
                mainHandler.post(() -> requestSave(filename, mime == null ? "application/octet-stream" : mime, finalBytes));
            } catch (Exception ex) {
                mainHandler.post(() -> Toast.makeText(this, "دریافت خروجی ناموفق بود: " + safeMessage(ex), Toast.LENGTH_LONG).show());
            } finally {
                if (connection != null) connection.disconnect();
            }
        }, "DABERIA-File-Download").start();
    }

    private String filenameFromDisposition(String disposition, String url) {
        if (disposition != null) {
            java.util.regex.Matcher m = java.util.regex.Pattern.compile("filename=\\\"?([^\\\";]+)", java.util.regex.Pattern.CASE_INSENSITIVE).matcher(disposition);
            if (m.find()) return m.group(1).trim();
        }
        try {
            String path = Uri.parse(url).getLastPathSegment();
            if (path != null && path.toLowerCase(java.util.Locale.ROOT).endsWith(".xlsx")) return path;
        } catch (Exception ignored) { }
        return "DABERIA-export.xlsx";
    }

    private void requestSave(String filename, String mimeType, byte[] bytes) {
        pendingSaveName = sanitizeFilename(filename);
        pendingSaveMime = mimeType == null ? "application/octet-stream" : mimeType;
        pendingSaveBytes = bytes;
        Intent intent = new Intent(Intent.ACTION_CREATE_DOCUMENT);
        intent.addCategory(Intent.CATEGORY_OPENABLE);
        intent.setType(pendingSaveMime);
        intent.putExtra(Intent.EXTRA_TITLE, pendingSaveName);
        try {
            startActivityForResult(intent, PICK_EXPORT);
        } catch (Exception ex) {
            pendingSaveBytes = null;
            Toast.makeText(this, "پنجره ذخیره فایل در دسترس نیست.", Toast.LENGTH_LONG).show();
        }
    }

    private String sanitizeFilename(String name) {
        if (name == null || name.trim().isEmpty()) return "DABERIA-export";
        return name.replaceAll("[\\\\/:*?\"<>|]", "_").trim();
    }

    @Override protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode == PICK_IMPORT) {
            if (pendingFileCallback != null) {
                Uri[] result = resultCode == RESULT_OK && data != null && data.getData() != null ? new Uri[]{data.getData()} : null;
                pendingFileCallback.onReceiveValue(result);
                pendingFileCallback = null;
            }
            return;
        }
        if (requestCode == PICK_EXPORT) {
            if (resultCode == RESULT_OK && data != null && data.getData() != null && pendingSaveBytes != null) {
                Uri uri = data.getData();
                byte[] bytes = pendingSaveBytes;
                pendingSaveBytes = null;
                new Thread(() -> {
                    try (OutputStream output = getContentResolver().openOutputStream(uri, "w")) {
                        if (output == null) throw new IllegalStateException("فایل مقصد قابل نوشتن نیست.");
                        output.write(bytes); output.flush();
                        mainHandler.post(() -> Toast.makeText(this, "فایل با موفقیت ذخیره شد.", Toast.LENGTH_LONG).show());
                    } catch (Exception ex) {
                        mainHandler.post(() -> Toast.makeText(this, "ذخیره فایل ناموفق بود: " + safeMessage(ex), Toast.LENGTH_LONG).show());
                    }
                }, "DABERIA-File-Save").start();
            } else {
                pendingSaveBytes = null;
            }
        }
    }

    private void printCurrentPage() {
        try {
            PrintManager manager = (PrintManager) getSystemService(PRINT_SERVICE);
            PrintDocumentAdapter adapter = webView.createPrintDocumentAdapter("DABERIA-report");
            manager.print("DABERIA-report", adapter, new PrintAttributes.Builder()
                    .setMediaSize(PrintAttributes.MediaSize.ISO_A4)
                    .setResolution(new PrintAttributes.Resolution("daberia", "DABERIA", 300, 300))
                    .setColorMode(PrintAttributes.COLOR_MODE_COLOR)
                    .setMinMargins(PrintAttributes.Margins.NO_MARGINS)
                    .build());
        } catch (Exception ex) {
            Toast.makeText(this, "چاپ این گزارش در دسترس نیست: " + safeMessage(ex), Toast.LENGTH_LONG).show();
        }
    }

    private void printHtmlDocument(String html) {
        if (html == null || html.trim().isEmpty()) return;
        runOnUiThread(() -> {
            try {
                if (printWebView != null) { printWebView.destroy(); printWebView = null; }
                printWebView = new WebView(this);
                printWebView.getSettings().setJavaScriptEnabled(false);
                printWebView.setAlpha(0.01f);
                printWebView.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
                rootLayout.addView(printWebView, new FrameLayout.LayoutParams(-1, -1));
                printWebView.setWebViewClient(new WebViewClient() {
                    @Override public void onPageFinished(WebView view, String url) {
                        PrintManager manager = (PrintManager) getSystemService(PRINT_SERVICE);
                        PrintDocumentAdapter adapter = view.createPrintDocumentAdapter("DABERIA-management-report");
                        manager.print("DABERIA-management-report", adapter, new PrintAttributes.Builder()
                                .setMediaSize(PrintAttributes.MediaSize.ISO_A4)
                                .setColorMode(PrintAttributes.COLOR_MODE_COLOR)
                                .build());
                    }
                });
                printWebView.loadDataWithBaseURL(BASE_URL + "/", html, "text/html", "UTF-8", null);
            } catch (Exception ex) {
                Toast.makeText(this, "آماده‌سازی چاپ گزارش ناموفق بود.", Toast.LENGTH_LONG).show();
            }
        });
    }

    @Override public void onBackPressed() {
        if (webView != null && webView.canGoBack()) {
            webView.goBack();
        } else {
            new AlertDialog.Builder(this)
                    .setTitle("خروج از دبیریا")
                    .setMessage("از برنامه خارج می‌شوید؟ اطلاعات ذخیره‌شده باقی می‌ماند.")
                    .setNegativeButton("ادامه کار", (d, w) -> d.dismiss())
                    .setPositiveButton("خروج", (d, w) -> finish())
                    .show();
        }
    }

    @Override protected void onDestroy() {
        if (pendingFileCallback != null) { pendingFileCallback.onReceiveValue(null); pendingFileCallback = null; }
        if (webView != null) { webView.stopLoading(); webView.destroy(); webView = null; }
        if (printWebView != null) { printWebView.destroy(); printWebView = null; }
        // Release the private loopback listener when the activity exits. A later launch
        // in the same Android process will initialize the local engine again.
        try {
            if (Python.isStarted()) Python.getInstance().getModule("daberia_mobile").callAttr("stop_server");
        } catch (Exception ex) {
            Log.w(TAG, "Could not stop the local engine cleanly", ex);
        }
        startupExecutor.shutdown();
        super.onDestroy();
    }

    private final class DaberiaBridge {
        @JavascriptInterface public void saveText(String filename, String content, String mimeType) {
            final byte[] bytes = (content == null ? "" : content).getBytes(StandardCharsets.UTF_8);
            mainHandler.post(() -> requestSave(filename, mimeType, bytes));
        }

        @JavascriptInterface public void saveBase64(String filename, String mimeType, String base64) {
            try {
                final byte[] bytes = Base64.decode(base64 == null ? "" : base64, Base64.DEFAULT);
                mainHandler.post(() -> requestSave(filename, mimeType, bytes));
            } catch (Exception ex) {
                mainHandler.post(() -> Toast.makeText(MainActivity.this, "ساخت فایل خروجی ناموفق بود.", Toast.LENGTH_LONG).show());
            }
        }

        @JavascriptInterface public void printPage() {
            mainHandler.post(() -> printCurrentPage());
        }

        @JavascriptInterface public void printHtml(String html) {
            printHtmlDocument(html);
        }

        @JavascriptInterface public void exitApp() {
            mainHandler.post(() -> finish());
        }
    }
}
