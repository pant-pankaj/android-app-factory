"""What each technology offers for each need an app may have.

An entry is one of:
- built_in: the platform or framework already covers it, so no dependency is added;
- auto: a package the Factory adds to the generated project (version pinned here, or,
  for Expo and Capacitor, resolved to the framework-compatible version at first build);
- manual: a package that needs client-side setup (API keys, a Firebase project, extra
  build configuration) or a version check, so it is recorded in TECH_STACK.md but not
  added automatically.

Nothing is added because "every app has it". A need only appears in an app's plan when
its brief calls for it (see decide.needs_for).
"""

from __future__ import annotations

# need -> human description
NEEDS: dict[str, str] = {
    "local_database": "store business records on the device",
    "http_client": "talk to the backend or third-party APIs",
    "secure_storage": "keep tokens and sensitive values encrypted on the device",
    "background_work": "sync or process data when the app is not open",
    "image_loading": "show remote images efficiently",
    "image_capture": "take or pick photos",
    "location": "read the device location",
    "maps": "show maps",
    "push": "receive push notifications from a server",
    "local_notifications": "show reminders scheduled on the device",
    "biometric": "unlock with fingerprint or face",
    "barcode": "scan barcodes or QR codes",
    "bluetooth": "talk to Bluetooth devices",
    "file_share": "export or share files",
    "audio": "record audio",
    "payments": "take payments",
    "contacts": "read the address book",
    "state_management": "share state between screens",
    "localization": "show the app in more than one language",
    "analytics": "measure usage",
    "crash_reporting": "report crashes",
}


def _b(note: str) -> dict:
    return {"status": "built_in", "packages": [], "note": note}


def _a(*packages: tuple[str, str, str], note: str = "") -> dict:
    return {"status": "auto", "packages": [{"name": n, "version": v, "scope": s} for n, v, s in packages], "note": note}


def _m(*packages: tuple[str, str, str], note: str) -> dict:
    return {"status": "manual", "packages": [{"name": n, "version": v, "scope": s} for n, v, s in packages], "note": note}


EXPO = "SDK-matched"      # resolved by `npx expo install` at first build
NPM_LATEST = "latest-compatible"  # resolved by npm at first build, then locked

CATALOG: dict[str, dict[str, dict]] = {
    "native": {
        "local_database": _a(("androidx.room:room-runtime", "2.6.1", "implementation"),
                             ("androidx.room:room-compiler", "2.6.1", "annotationProcessor")),
        "http_client": _a(("com.squareup.okhttp3:okhttp", "4.12.0", "implementation")),
        "secure_storage": _a(("androidx.security:security-crypto", "1.0.0", "implementation")),
        "background_work": _a(("androidx.work:work-runtime", "2.9.1", "implementation")),
        "image_loading": _a(("com.github.bumptech.glide:glide", "4.16.0", "implementation")),
        "image_capture": _a(("androidx.core:core", "1.13.1", "implementation"),
                            note="Camera and photo picker run through system intents; androidx.core supplies FileProvider for the captured file. No CAMERA permission needed."),
        "location": _b("android.location.LocationManager"),
        "maps": _m(("com.google.android.gms:play-services-maps", "19.0.0", "implementation"),
                   note="Needs the client's Google Maps API key and billing account."),
        "push": _m(("com.google.firebase:firebase-messaging", "24.1.0", "implementation"),
                   note="Needs the client's own Firebase project and google-services.json."),
        "local_notifications": _b("android.app.NotificationManager"),
        "biometric": _a(("androidx.biometric:biometric", "1.1.0", "implementation")),
        "barcode": _a(("com.google.mlkit:barcode-scanning", "17.3.0", "implementation"),
                      note="Bundled model; works offline."),
        "bluetooth": _b("android.bluetooth APIs"),
        "file_share": _a(("androidx.core:core", "1.13.1", "implementation"), note="FileProvider for sharing files."),
        "audio": _b("android.media.MediaRecorder"),
        "payments": _m(note="Payment provider SDK chosen with the client (e.g. their gateway's Android SDK)."),
        "contacts": _b("ContactsContract via ContentResolver"),
        "state_management": _a(("androidx.lifecycle:lifecycle-viewmodel", "2.8.7", "implementation"),
                               ("androidx.lifecycle:lifecycle-livedata", "2.8.7", "implementation")),
        "localization": _b("Android string resources per locale (res/values-xx)"),
        "analytics": _m(note="Chosen with the client; must match the privacy policy and Data Safety form."),
        "crash_reporting": _m(note="Chosen with the client (e.g. a self-hosted Sentry); needs consent wording."),
    },
    "flutter": {
        "local_database": _a(("sqflite", "^2.4.1", "dependencies"), ("path", "^1.9.0", "dependencies")),
        "http_client": _a(("http", "^1.2.2", "dependencies")),
        "secure_storage": _a(("flutter_secure_storage", "^9.2.2", "dependencies")),
        "background_work": _m(("workmanager", "check", "dependencies"),
                              note="Check plugin compatibility with the installed Flutter version before adding."),
        "image_loading": _a(("cached_network_image", "^3.4.1", "dependencies")),
        "image_capture": _a(("image_picker", "^1.1.2", "dependencies"),
                            note="Uses the system camera and photo picker; no media permission needed."),
        "location": _a(("geolocator", "^13.0.2", "dependencies")),
        "maps": _m(("google_maps_flutter", "check", "dependencies"), note="Needs the client's Google Maps API key."),
        "push": _m(("firebase_messaging", "check", "dependencies"), note="Needs the client's own Firebase project."),
        "local_notifications": _m(("flutter_local_notifications", "check", "dependencies"),
                                  note="Needs core library desugaring enabled in android/app/build.gradle."),
        "biometric": _a(("local_auth", "^2.3.0", "dependencies"),
                        note="MainActivity must extend FlutterFragmentActivity when this is implemented."),
        "barcode": _a(("mobile_scanner", "^6.0.2", "dependencies")),
        "bluetooth": _m(("flutter_blue_plus", "check", "dependencies"), note="Review licence terms before use."),
        "file_share": _a(("share_plus", "^10.1.4", "dependencies")),
        "audio": _m(("record", "check", "dependencies"), note="Pick and verify a recorder plugin."),
        "payments": _m(note="Payment provider plugin chosen with the client."),
        "contacts": _m(("flutter_contacts", "check", "dependencies"), note="Verify plugin maintenance before use."),
        "state_management": _a(("provider", "^6.1.2", "dependencies")),
        "state_management_large": _a(("flutter_riverpod", "^2.6.1", "dependencies")),
        "localization": _a(("flutter_localizations", "sdk", "dependencies"), note="Flutter SDK package."),
        "analytics": _m(note="Chosen with the client; must match the privacy policy and Data Safety form."),
        "crash_reporting": _m(note="Chosen with the client; needs consent wording."),
    },
    "react_native": {
        "local_database": _a(("expo-sqlite", EXPO, "expo")),
        "http_client": _b("fetch (built into React Native)"),
        "secure_storage": _a(("expo-secure-store", EXPO, "expo")),
        "background_work": _a(("expo-background-task", EXPO, "expo")),
        "image_loading": _a(("expo-image", EXPO, "expo")),
        "image_capture": _a(("expo-image-picker", EXPO, "expo")),
        "location": _a(("expo-location", EXPO, "expo")),
        "maps": _m(("react-native-maps", EXPO, "expo"), note="Needs the client's Google Maps API key."),
        "push": _m(("expo-notifications", EXPO, "expo"), note="Needs the client's Firebase credentials for FCM."),
        "local_notifications": _a(("expo-notifications", EXPO, "expo")),
        "biometric": _a(("expo-local-authentication", EXPO, "expo")),
        "barcode": _a(("expo-camera", EXPO, "expo")),
        "bluetooth": _m(note="Needs a native Bluetooth module and a development build."),
        "file_share": _a(("expo-sharing", EXPO, "expo")),
        "audio": _a(("expo-audio", EXPO, "expo")),
        "payments": _m(note="Payment provider SDK chosen with the client."),
        "contacts": _a(("expo-contacts", EXPO, "expo")),
        "state_management": _a(("zustand", NPM_LATEST, "expo")),
        "localization": _a(("expo-localization", EXPO, "expo")),
        "analytics": _m(note="Chosen with the client; must match the privacy policy and Data Safety form."),
        "crash_reporting": _m(note="Chosen with the client; needs consent wording."),
    },
    "maui": {
        "local_database": _a(("sqlite-net-pcl", "1.9.172", "nuget"), ("SQLitePCLRaw.bundle_green", "2.1.10", "nuget")),
        "http_client": _b("System.Net.Http.HttpClient"),
        "secure_storage": _b("Microsoft.Maui.Storage.SecureStorage"),
        "background_work": _m(note="Android WorkManager binding (Xamarin.AndroidX.Work.Runtime); verify version against .NET for Android."),
        "image_loading": _b("MAUI Image with UriImageSource caching"),
        "image_capture": _b("Microsoft.Maui.Media.MediaPicker"),
        "location": _b("Microsoft.Maui.Devices.Sensors.Geolocation"),
        "maps": _m(("Microsoft.Maui.Controls.Maps", "$(MauiVersion)", "nuget"), note="Needs the client's Google Maps API key."),
        "push": _m(note="Needs the client's own Firebase project and a push plugin."),
        "local_notifications": _m(note="Pick a maintained local-notification plugin and verify it on .NET 10."),
        "biometric": _m(note="Pick a maintained biometric plugin and verify it on .NET 10."),
        "barcode": _m(note="Pick a maintained barcode plugin and verify it on .NET 10."),
        "bluetooth": _m(note="Pick a maintained Bluetooth plugin and verify it on .NET 10."),
        "file_share": _b("Microsoft.Maui.ApplicationModel.DataTransfer.Share"),
        "audio": _m(note="Pick a maintained audio plugin and verify it on .NET 10."),
        "payments": _m(note="Payment provider SDK chosen with the client."),
        "contacts": _b("Microsoft.Maui.ApplicationModel.Communication.Contacts"),
        "state_management": _a(("CommunityToolkit.Mvvm", "8.3.2", "nuget")),
        "localization": _b(".resx resources per culture"),
        "analytics": _m(note="Chosen with the client; must match the privacy policy and Data Safety form."),
        "crash_reporting": _m(note="Chosen with the client; needs consent wording."),
    },
    "capacitor": {
        "local_database": _b("IndexedDB in the WebView (no plugin)"),
        "http_client": _b("fetch, with CapacitorHttp from @capacitor/core"),
        "secure_storage": _m(note="Pick an encrypted storage plugin; @capacitor/preferences is not encrypted."),
        "background_work": _m(note="Background runner plugins need careful review; record the choice here."),
        "image_loading": _b("WebView <img> with HTTP caching"),
        "image_capture": _a(("@capacitor/camera", NPM_LATEST, "npm")),
        "location": _a(("@capacitor/geolocation", NPM_LATEST, "npm")),
        "maps": _m(("@capacitor/google-maps", NPM_LATEST, "npm"), note="Needs the client's Google Maps API key."),
        "push": _m(("@capacitor/push-notifications", NPM_LATEST, "npm"), note="Needs the client's own Firebase project."),
        "local_notifications": _a(("@capacitor/local-notifications", NPM_LATEST, "npm")),
        "biometric": _m(note="Pick a maintained biometric plugin."),
        "barcode": _m(note="Pick a maintained barcode plugin."),
        "bluetooth": _m(note="Pick a maintained Bluetooth plugin."),
        "file_share": _a(("@capacitor/share", NPM_LATEST, "npm")),
        "audio": _m(note="Pick a maintained audio plugin."),
        "payments": _m(note="Payment provider SDK chosen with the client."),
        "contacts": _m(note="Pick a maintained contacts plugin."),
        "state_management": _b("Plain JavaScript modules"),
        "localization": _b("Intl APIs in the WebView"),
        "analytics": _m(note="Chosen with the client; must match the privacy policy and Data Safety form."),
        "crash_reporting": _m(note="Chosen with the client; needs consent wording."),
    },
}

# need -> Android permissions (name, runtime?)
PERMISSIONS: dict[str, list[tuple[str, bool]]] = {
    "http_client": [("android.permission.INTERNET", False)],
    "location": [("android.permission.ACCESS_COARSE_LOCATION", True)],
    "local_notifications": [("android.permission.POST_NOTIFICATIONS", True)],
    "push": [("android.permission.POST_NOTIFICATIONS", True)],
    "biometric": [("android.permission.USE_BIOMETRIC", False)],
    "barcode": [("android.permission.CAMERA", True)],
    "bluetooth": [("android.permission.BLUETOOTH_SCAN", True), ("android.permission.BLUETOOTH_CONNECT", True)],
    "audio": [("android.permission.RECORD_AUDIO", True)],
    "contacts": [("android.permission.READ_CONTACTS", True)],
    "background_work": [("android.permission.ACCESS_NETWORK_STATE", False)],
}
PRECISE_LOCATION = ("android.permission.ACCESS_FINE_LOCATION", True)

TECH_LABELS = {
    "native": "Native Android (Kotlin, Android Views)",
    "flutter": "Flutter (Dart)",
    "maui": ".NET MAUI (C#)",
    "react_native": "React Native with Expo (JavaScript)",
    "capacitor": "Ionic Capacitor (web app in a native shell)",
}
TOOLCHAINS = {
    "native": "Gradle 9.4, Android Gradle Plugin 9.2 with built-in Kotlin, JDK 17, compileSdk 36",
    "flutter": "Flutter stable channel, Dart 3.5+, JDK 17",
    "maui": ".NET 10 (net10.0-android), JDK 17",
    "react_native": "Expo SDK 58, React Native 0.88, Node 24, JDK 21",
    "capacitor": "Capacitor 9, Node 24, JDK 21",
}
