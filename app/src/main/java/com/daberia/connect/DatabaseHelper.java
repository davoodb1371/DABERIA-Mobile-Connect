package com.daberia.connect;

import android.content.ContentValues;
import android.content.Context;
import android.database.Cursor;
import android.database.sqlite.SQLiteDatabase;
import android.database.sqlite.SQLiteOpenHelper;
import android.database.sqlite.SQLiteConstraintException;

import java.util.HashSet;
import java.util.Set;

import org.json.JSONArray;
import org.json.JSONObject;

public final class DatabaseHelper extends SQLiteOpenHelper {
    private static final String DB_NAME = "daberia_local.db";
    private static final int DB_VERSION = 1;

    public DatabaseHelper(Context context) {
        super(context, DB_NAME, null, DB_VERSION);
    }

    @Override public void onConfigure(SQLiteDatabase db) {
        super.onConfigure(db);
        db.setForeignKeyConstraintsEnabled(true);
    }

    @Override public void onCreate(SQLiteDatabase db) {
        db.execSQL("CREATE TABLE equipment (id INTEGER PRIMARY KEY AUTOINCREMENT, code TEXT NOT NULL UNIQUE, name TEXT NOT NULL, location TEXT DEFAULT '', criticality TEXT DEFAULT 'medium', created_at INTEGER NOT NULL)");
        db.execSQL("CREATE TABLE maintenance (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, equipment_id INTEGER, priority TEXT NOT NULL DEFAULT 'normal', description TEXT DEFAULT '', status TEXT NOT NULL DEFAULT 'open', created_at INTEGER NOT NULL, updated_at INTEGER NOT NULL, closed_at INTEGER DEFAULT 0, FOREIGN KEY(equipment_id) REFERENCES equipment(id) ON DELETE SET NULL)");
        db.execSQL("CREATE TABLE audit_log (id INTEGER PRIMARY KEY AUTOINCREMENT, entity TEXT NOT NULL, entity_id INTEGER, action TEXT NOT NULL, details TEXT DEFAULT '', created_at INTEGER NOT NULL)");
        db.execSQL("CREATE INDEX idx_maintenance_status ON maintenance(status)");
        db.execSQL("CREATE INDEX idx_maintenance_equipment ON maintenance(equipment_id)");
    }

    @Override public void onUpgrade(SQLiteDatabase db, int oldVersion, int newVersion) {
        // Versioned migrations are added here; never silently drop user records.
    }

    public long saveEquipment(long id, String code, String name, String location, String criticality) {
        SQLiteDatabase db = getWritableDatabase();
        ContentValues v = new ContentValues();
        v.put("code", code.trim()); v.put("name", name.trim()); v.put("location", location.trim());
        v.put("criticality", criticality); v.put("created_at", System.currentTimeMillis());
        long result;
        try {
            if (id > 0) {
                v.remove("created_at");
                result = db.update("equipment", v, "id=?", new String[]{String.valueOf(id)}) > 0 ? id : -1;
            } else {
                result = db.insert("equipment", null, v);
            }
        } catch (SQLiteConstraintException ex) {
            return -1;
        }
        if (result > 0) log("equipment", result, id > 0 ? "update" : "create", name);
        return result;
    }

    public long saveMaintenance(long id, String title, long equipmentId, String priority, String description, String status) {
        SQLiteDatabase db = getWritableDatabase();
        long now = System.currentTimeMillis();
        ContentValues v = new ContentValues();
        v.put("title", title.trim());
        if (equipmentId > 0) v.put("equipment_id", equipmentId); else v.putNull("equipment_id");
        v.put("priority", priority); v.put("description", description.trim());
        v.put("status", status); v.put("updated_at", now);
        if ("closed".equals(status)) {
            long closedAt = id > 0 ? closedAtFor(id) : 0L;
            v.put("closed_at", closedAt > 0 ? closedAt : now);
        } else {
            v.put("closed_at", 0L);
        }
        long result;
        try {
            if (id > 0) {
                result = db.update("maintenance", v, "id=?", new String[]{String.valueOf(id)}) > 0 ? id : -1;
            } else {
                v.put("created_at", now);
                result = db.insert("maintenance", null, v);
            }
        } catch (SQLiteConstraintException ex) {
            return -1;
        }
        if (result > 0) log("maintenance", result, id > 0 ? "update" : "create", title);
        return result;
    }


    private long closedAtFor(long id) {
        try (Cursor c = getReadableDatabase().rawQuery(
                "SELECT closed_at FROM maintenance WHERE id=?",
                new String[]{String.valueOf(id)})) {
            return c.moveToFirst() ? c.getLong(0) : 0L;
        }
    }

    public Cursor equipmentList() { return getReadableDatabase().rawQuery("SELECT id,code,name,location,criticality FROM equipment ORDER BY name COLLATE NOCASE", null); }
    public Cursor maintenanceList(String search) {
        String q = "%" + (search == null ? "" : search.trim()) + "%";
        return getReadableDatabase().rawQuery(
            "SELECT m.id,m.title,m.equipment_id,m.priority,m.description,m.status,m.created_at,m.updated_at,m.closed_at,COALESCE(e.name,'بدون تجهیز') AS equipment_name " +
            "FROM maintenance m LEFT JOIN equipment e ON e.id=m.equipment_id WHERE m.title LIKE ? OR m.description LIKE ? OR e.name LIKE ? OR CAST(m.id AS TEXT) LIKE ? ORDER BY m.created_at DESC",
            new String[]{q,q,q,q});
    }
    public Cursor getEquipment(long id) { return getReadableDatabase().rawQuery("SELECT id,code,name,location,criticality FROM equipment WHERE id=?", new String[]{String.valueOf(id)}); }
    public Cursor getMaintenance(long id) {
        return getReadableDatabase().rawQuery("SELECT id,title,equipment_id,priority,description,status FROM maintenance WHERE id=?", new String[]{String.valueOf(id)});
    }
    public void deleteEquipment(long id) { getWritableDatabase().delete("equipment", "id=?", new String[]{String.valueOf(id)}); log("equipment",id,"delete",""); }
    public void deleteMaintenance(long id) { getWritableDatabase().delete("maintenance", "id=?", new String[]{String.valueOf(id)}); log("maintenance",id,"delete",""); }

    public int count(String table, String where) {
        if (!"equipment".equals(table) && !"maintenance".equals(table)) throw new IllegalArgumentException("Invalid table");
        try (Cursor c = getReadableDatabase().rawQuery("SELECT COUNT(*) FROM " + table + (where == null ? "" : " WHERE " + where), null)) {
            return c.moveToFirst() ? c.getInt(0) : 0;
        }
    }
    public double averageRepairHours() {
        try (Cursor c = getReadableDatabase().rawQuery("SELECT AVG(closed_at-created_at)/3600000.0 FROM maintenance WHERE status='closed' AND closed_at>created_at", null)) {
            return c.moveToFirst() && !c.isNull(0) ? c.getDouble(0) : 0.0;
        }
    }
    public int countPriority(String priority) {
        try (Cursor c = getReadableDatabase().rawQuery("SELECT COUNT(*) FROM maintenance WHERE priority=?", new String[]{priority})) {
            return c.moveToFirst() ? c.getInt(0) : 0;
        }
    }

    private void log(String entity, long id, String action, String details) {
        ContentValues v = new ContentValues(); v.put("entity", entity); v.put("entity_id", id);
        v.put("action", action); v.put("details", details); v.put("created_at", System.currentTimeMillis());
        getWritableDatabase().insert("audit_log", null, v);
    }

    public JSONObject makeBackup() throws Exception {
        JSONObject root = new JSONObject(); root.put("format", "DABERIA-ANDROID-BACKUP"); root.put("version", 1);
        JSONArray eq = new JSONArray();
        try (Cursor c = getReadableDatabase().rawQuery("SELECT id,code,name,location,criticality,created_at FROM equipment ORDER BY id", null)) {
            while (c.moveToNext()) { JSONObject o = new JSONObject(); o.put("id",c.getLong(0)); o.put("code",c.getString(1)); o.put("name",c.getString(2)); o.put("location",c.getString(3)); o.put("criticality",c.getString(4)); o.put("created_at",c.getLong(5)); eq.put(o); }
        }
        JSONArray requests = new JSONArray();
        try (Cursor c = getReadableDatabase().rawQuery("SELECT id,title,equipment_id,priority,description,status,created_at,updated_at,closed_at FROM maintenance ORDER BY id", null)) {
            while (c.moveToNext()) { JSONObject o = new JSONObject(); o.put("id",c.getLong(0)); o.put("title",c.getString(1)); if(c.isNull(2)) o.put("equipment_id",JSONObject.NULL); else o.put("equipment_id",c.getLong(2)); o.put("priority",c.getString(3)); o.put("description",c.getString(4)); o.put("status",c.getString(5)); o.put("created_at",c.getLong(6)); o.put("updated_at",c.getLong(7)); o.put("closed_at",c.getLong(8)); requests.put(o); }
        }
        root.put("equipment", eq); root.put("maintenance", requests); root.put("exported_at", System.currentTimeMillis());
        return root;
    }


    private void validateBackup(JSONArray equipment, JSONArray requests) throws Exception {
        Set<Long> equipmentIds = new HashSet<>();
        Set<String> equipmentCodes = new HashSet<>();
        for (int i = 0; i < equipment.length(); i++) {
            JSONObject item = equipment.getJSONObject(i);
            long id = item.getLong("id");
            String code = item.getString("code").trim();
            String name = item.getString("name").trim();
            String criticality = item.optString("criticality", "medium");
            if (id <= 0 || code.isEmpty() || name.isEmpty() || !equipmentIds.add(id) || !equipmentCodes.add(code.toLowerCase(java.util.Locale.ROOT))) {
                throw new IllegalArgumentException("اطلاعات تجهیزات در فایل پشتیبان معتبر یا یکتا نیست.");
            }
            if (!"medium".equals(criticality) && !"high".equals(criticality) && !"critical".equals(criticality)) {
                throw new IllegalArgumentException("سطح اهمیت یکی از تجهیزات در فایل پشتیبان معتبر نیست.");
            }
        }
        Set<Long> requestIds = new HashSet<>();
        for (int i = 0; i < requests.length(); i++) {
            JSONObject item = requests.getJSONObject(i);
            long id = item.getLong("id");
            if (id <= 0 || !requestIds.add(id) || item.getString("title").trim().isEmpty()) {
                throw new IllegalArgumentException("اطلاعات درخواست‌ها در فایل پشتیبان معتبر یا یکتا نیست.");
            }
            String priority = item.optString("priority", "normal");
            String status = item.optString("status", "open");
            if (!"normal".equals(priority) && !"high".equals(priority) && !"urgent".equals(priority)) {
                throw new IllegalArgumentException("اولویت یکی از درخواست‌ها در فایل پشتیبان معتبر نیست.");
            }
            if (!"open".equals(status) && !"in_progress".equals(status) && !"waiting".equals(status) && !"closed".equals(status)) {
                throw new IllegalArgumentException("وضعیت یکی از درخواست‌ها در فایل پشتیبان معتبر نیست.");
            }
            if (!item.isNull("equipment_id") && !equipmentIds.contains(item.getLong("equipment_id"))) {
                throw new IllegalArgumentException("یکی از درخواست‌ها به تجهیزی ناموجود اشاره می‌کند.");
            }
        }
    }

    public void restoreBackup(JSONObject root) throws Exception {
        if (!"DABERIA-ANDROID-BACKUP".equals(root.optString("format")) || root.optInt("version") != 1)
            throw new IllegalArgumentException("ساختار فایل پشتیبان دبیریا معتبر نیست.");
        JSONArray eq = root.getJSONArray("equipment"); JSONArray requests = root.getJSONArray("maintenance");
        validateBackup(eq, requests);
        SQLiteDatabase db = getWritableDatabase(); db.beginTransaction();
        try {
            db.delete("maintenance", null, null); db.delete("equipment", null, null);
            for (int i=0;i<eq.length();i++) {
                JSONObject o=eq.getJSONObject(i); ContentValues v=new ContentValues();
                v.put("id",o.getLong("id")); v.put("code",o.getString("code")); v.put("name",o.getString("name"));
                v.put("location",o.optString("location","")); v.put("criticality",o.optString("criticality","medium")); v.put("created_at",o.optLong("created_at",System.currentTimeMillis()));
                db.insertOrThrow("equipment",null,v);
            }
            for (int i=0;i<requests.length();i++) {
                JSONObject o=requests.getJSONObject(i); ContentValues v=new ContentValues();
                v.put("id",o.getLong("id")); v.put("title",o.getString("title"));
                if(o.isNull("equipment_id")) v.putNull("equipment_id"); else v.put("equipment_id",o.getLong("equipment_id"));
                v.put("priority",o.optString("priority","normal")); v.put("description",o.optString("description",""));
                v.put("status",o.optString("status","open")); v.put("created_at",o.optLong("created_at",System.currentTimeMillis()));
                v.put("updated_at",o.optLong("updated_at",System.currentTimeMillis())); v.put("closed_at",o.optLong("closed_at",0));
                db.insertOrThrow("maintenance",null,v);
            }
            log("backup",0,"restore",requests.length()+" requests / "+eq.length()+" equipment");
            db.setTransactionSuccessful();
        } finally { db.endTransaction(); }
    }
}
