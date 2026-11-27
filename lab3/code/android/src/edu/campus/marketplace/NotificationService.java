package edu.campus.marketplace;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Intent;
import android.content.SharedPreferences;
import android.os.IBinder;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.TimeUnit;
import org.json.JSONArray;
import org.json.JSONObject;

/** Sync incoming marketplace events while the local backend is connected. */
public final class NotificationService extends Service {
  private static final String EVENTS = "market-events-alerts";
  private static final String SYNC = "market-sync";
  private final ScheduledExecutorService worker = Executors.newSingleThreadScheduledExecutor();
  private NotificationManager manager;
  private SharedPreferences prefs;

  /** Upgrade the original default while preserving explicit user preferences. */
  static String eventChannel(NotificationManager notifications) {
    NotificationChannel previous = notifications.getNotificationChannel("market-events");
    if (previous != null && (android.os.Build.VERSION.SDK_INT < 29
        || previous.hasUserSetImportance()
        || previous.getImportance() == NotificationManager.IMPORTANCE_NONE)) {
      return "market-events";
    }
    return EVENTS;
  }

  @Override
  public void onCreate() {
    super.onCreate();
    prefs = getSharedPreferences("notifications", MODE_PRIVATE);
    manager = getSystemService(NotificationManager.class);
    NotificationChannel channel = new NotificationChannel(
        EVENTS, "交易与审核提醒", NotificationManager.IMPORTANCE_HIGH);
    channel.enableVibration(true);
    manager.createNotificationChannel(channel);
    manager.createNotificationChannel(new NotificationChannel(
        SYNC, "后台消息连接", NotificationManager.IMPORTANCE_LOW));
    worker.scheduleWithFixedDelay(this::poll, 1, 5, TimeUnit.SECONDS);
  }

  @Override
  public int onStartCommand(Intent intent, int flags, int startId) {
    if (prefs.getString("user", "").isEmpty()) {
      stopSelf();
      return START_NOT_STICKY;
    }
    startForeground(1, new Notification.Builder(this, SYNC)
        .setSmallIcon(android.R.drawable.ic_popup_sync)
        .setContentTitle("校园拾光消息连接中")
        .setContentText("保持与电脑连接，接收交易和审核通知")
        .setContentIntent(destination("trades/buy", prefs.getString("user", ""), 1))
        .setOngoing(true).build());
    return START_STICKY;
  }

  private PendingIntent destination(String route, String recipient, int id) {
    Intent intent = new Intent(this, MainActivity.class)
        .putExtra("route", route).putExtra("recipient", recipient)
        .addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_SINGLE_TOP);
    return PendingIntent.getActivity(this, id, intent,
        PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
  }

  private void poll() {
    String user = prefs.getString("user", "");
    if (user.isEmpty()) {
      return;
    }
    HttpURLConnection connection = null;
    try {
      long cursor = prefs.getLong("cursor-" + user, -1);
      connection = (HttpURLConnection) new URL(
          "http://127.0.0.1:8871/api/notifications").openConnection();
      connection.setConnectTimeout(4000);
      connection.setReadTimeout(4000);
      connection.setRequestMethod("POST");
      connection.setRequestProperty("Content-Type", "application/json");
      connection.setRequestProperty("Origin", "http://127.0.0.1:8871");
      connection.setRequestProperty("Cookie", prefs.getString("cookie", ""));
      connection.setDoOutput(true);
      byte[] body = new JSONObject().put("after", cursor).toString()
          .getBytes(StandardCharsets.UTF_8);
      try (java.io.OutputStream output = connection.getOutputStream()) {
        output.write(body);
      }
      int status = connection.getResponseCode();
      if (status != 200) {
        android.util.Log.w("CampusSync", "Notification API status=" + status);
        return;
      }
      ByteArrayOutputStream buffer = new ByteArrayOutputStream();
      try (InputStream input = connection.getInputStream()) {
        byte[] bytes = new byte[4096];
        int count;
        while ((count = input.read(bytes)) != -1) {
          buffer.write(bytes, 0, count);
        }
      }
      JSONObject result = new JSONObject(buffer.toString("UTF-8"));
      if (result.getJSONArray("events").length() > 0) {
        android.util.Log.i("CampusSync", "Received events="
            + result.getJSONArray("events").length());
      }
      // Login changes and notification delivery share the main thread.
      new android.os.Handler(getMainLooper()).post(() -> deliver(user, result));
    } catch (java.io.IOException | org.json.JSONException failure) {
      android.util.Log.d("CampusSync", "Backend unavailable, will retry");
    } finally {
      if (connection != null) {
        connection.disconnect();
      }
    }
  }

  private void deliver(String user, JSONObject result) {
    if (!user.equals(prefs.getString("user", ""))) {
      return;
    }
    try {
      JSONArray events = result.getJSONArray("events");
      if (events.length() > 0 && !manager.areNotificationsEnabled()) {
        return;
      }
      for (int index = 0; index < events.length(); index++) {
        JSONObject event = events.getJSONObject(index);
        int id = event.getInt("id") + 100;
        manager.notify(id, new Notification.Builder(this, eventChannel(manager))
            .setPriority(Notification.PRIORITY_HIGH)
            .setCategory(Notification.CATEGORY_EVENT)
            .setSmallIcon(android.R.drawable.ic_dialog_info)
            .setContentTitle(event.getString("title"))
            .setContentText(event.getString("body"))
            .setContentIntent(destination(event.getString("route"), user, id))
            .setAutoCancel(true).setOnlyAlertOnce(true).build());
      }
      prefs.edit().putLong("cursor-" + user, result.getLong("cursor")).apply();
    } catch (org.json.JSONException | SecurityException failure) {
      android.util.Log.w("CampusSync", "Could not deliver notification", failure);
    }
  }

  @Override
  public void onDestroy() {
    android.util.Log.i("CampusSync", "Notification service destroyed");
    worker.shutdownNow();
    super.onDestroy();
  }

  @Override
  public void onTaskRemoved(Intent rootIntent) {
    android.util.Log.i("CampusSync", "Task removed; keeping notification service running");
    super.onTaskRemoved(rootIntent);
  }

  @Override
  public IBinder onBind(Intent intent) {
    return null;
  }
}
