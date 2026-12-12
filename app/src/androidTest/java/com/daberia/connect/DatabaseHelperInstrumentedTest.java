package com.daberia.connect;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertTrue;

import android.content.Context;
import android.database.Cursor;
import android.database.sqlite.SQLiteDatabase;

import androidx.test.ext.junit.runners.AndroidJUnit4;
import androidx.test.platform.app.InstrumentationRegistry;

import org.json.JSONObject;
import org.junit.After;
import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;

@RunWith(AndroidJUnit4.class)
public class DatabaseHelperInstrumentedTest {
    private Context context;
    private DatabaseHelper database;

    @Before
    public void setUp() {
        context = InstrumentationRegistry.getInstrumentation().getTargetContext();
        context.deleteDatabase("daberia_local.db");
        database = new DatabaseHelper(context);
    }

    @After
    public void tearDown() {
        if (database != null) database.close();
        context.deleteDatabase("daberia_local.db");
    }

    @Test
    public void offlineCrudForeignKeysBackupAndPersistenceWork() throws Exception {
        SQLiteDatabase sql = database.getWritableDatabase();
        try (Cursor c = sql.rawQuery("PRAGMA foreign_keys", null)) {
            assertTrue(c.moveToFirst());
            assertEquals(1, c.getInt(0));
        }

        long equipmentId = database.saveEquipment(0, "P-101", "پمپ اصلی", "سالن یک", "critical");
        assertTrue(equipmentId > 0);
        assertEquals(-1, database.saveEquipment(0, "P-101", "تجهیز تکراری", "", "medium"));

        long requestId = database.saveMaintenance(0, "خرابی یاتاقان", equipmentId,
                "urgent", "لرزش بیش از حد", "open");
        assertTrue(requestId > 0);
        assertEquals(1, database.count("equipment", null));
        assertEquals(1, database.count("maintenance", null));

        assertTrue(database.saveMaintenance(requestId, "خرابی یاتاقان", equipmentId,
                "urgent", "در حال تعمیر", "closed") > 0);
        long firstClosedAt;
        try (Cursor c = sql.rawQuery("SELECT closed_at FROM maintenance WHERE id=?",
                new String[]{String.valueOf(requestId)})) {
            assertTrue(c.moveToFirst());
            firstClosedAt = c.getLong(0);
        }
        Thread.sleep(5L);
        database.saveMaintenance(requestId, "خرابی یاتاقان", equipmentId,
                "urgent", "شرح تکمیل‌شده اصلاح شد", "closed");
        try (Cursor c = sql.rawQuery("SELECT closed_at FROM maintenance WHERE id=?",
                new String[]{String.valueOf(requestId)})) {
            assertTrue(c.moveToFirst());
            assertEquals("ویرایش درخواست بسته‌شده نباید تاریخ بستن را جابه‌جا کند", firstClosedAt, c.getLong(0));
        }

        JSONObject backup = database.makeBackup();
        assertEquals(1, backup.getJSONArray("equipment").length());
        assertEquals(1, backup.getJSONArray("maintenance").length());

        database.deleteEquipment(equipmentId);
        try (Cursor c = sql.rawQuery("SELECT equipment_id FROM maintenance WHERE id=?",
                new String[]{String.valueOf(requestId)})) {
            assertTrue(c.moveToFirst());
            assertTrue("حذف تجهیز باید ارتباط درخواست را امن و بدون رکورد یتیم خالی کند", c.isNull(0));
        }

        database.saveEquipment(0, "M-200", "موتور آزمایشی", "کارگاه", "medium");
        database.restoreBackup(backup);
        assertEquals(1, database.count("equipment", null));
        assertEquals(1, database.count("maintenance", null));

        JSONObject invalid = new JSONObject(backup.toString());
        invalid.getJSONArray("maintenance").getJSONObject(0).put("equipment_id", 999999L);
        boolean rejected = false;
        try {
            database.restoreBackup(invalid);
        } catch (IllegalArgumentException expected) {
            rejected = true;
        }
        assertTrue("فایل پشتیبان با ارجاع تجهیز ناموجود باید پیش از تغییر داده‌ها رد شود", rejected);
        assertEquals("رد فایل نامعتبر نباید اطلاعات فعلی را حذف کند", 1, database.count("equipment", null));
        assertEquals(1, database.count("maintenance", null));

        database.close();
        database = new DatabaseHelper(context);
        assertEquals("داده‌ها باید پس از بستن و بازکردن دیتابیس باقی بمانند", 1,
                database.count("equipment", null));
        assertEquals(1, database.count("maintenance", null));

        try (Cursor c = database.maintenanceList("یاتاقان")) {
            assertNotNull(c);
            assertTrue(c.moveToFirst());
            assertEquals(requestId, c.getLong(0));
            assertFalse(c.isClosed());
        }
    }
}
