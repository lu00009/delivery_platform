import java.util.Base64

plugins {
    id("com.android.application")
    // The Flutter Gradle Plugin must be applied after the Android and Kotlin Gradle plugins.
    id("dev.flutter.flutter-gradle-plugin")
}

// Flavor values from `--dart-define-from-file=config/<flavor>.json`. Flutter
// passes every define to Gradle as the base64 list in the "dart-defines"
// property. Without it (e.g. `./gradlew signingReport`), dev values are used,
// so a build without a flavor never takes the production application ID.
val dartDefines: Map<String, String> =
    (project.findProperty("dart-defines") as String?)
        ?.split(",")
        ?.mapNotNull { encoded ->
            val pair = String(Base64.getDecoder().decode(encoded), Charsets.UTF_8)
            val i = pair.indexOf('=')
            if (i > 0) pair.substring(0, i) to pair.substring(i + 1) else null
        }
        ?.toMap()
        ?: emptyMap()

android {
    // AGP 9 needs this for resValue("string", "app_name", ...) below.
    buildFeatures {
        resValues = true
    }

    namespace = "com.adamago.courier"
    // permission_handler_android and flutter_local_notifications (through
    // androidx.core 1.19) need compileSdk 37; Flutter's default is 36. The
    // target SDK stays Flutter's.
    compileSdk = 37
    ndkVersion = flutter.ndkVersion

    compileOptions {
        // flutter_local_notifications (offers, part 2) needs desugaring.
        isCoreLibraryDesugaringEnabled = true
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    defaultConfig {
        // dev: com.adamago.<app>.dev, staging: .staging, prod: no suffix.
        applicationId = "com.adamago.courier"
        applicationIdSuffix = dartDefines["APP_ID_SUFFIX"] ?: ".dev"
        resValue("string", "app_name", dartDefines["APP_NAME"] ?: "AdamaGo Courier Dev")
        minSdk = flutter.minSdkVersion
        targetSdk = flutter.targetSdkVersion
        // Uses the version code from pubspec.yaml. When using split APKs, 1000 * ABI_VERSION
        // is added automatically by Flutter. (https://developer.android.com/studio/build/configure-apk-splits#configure-APK-versions)
        // You can force using the value of versionCode by specifying the `-P force-version-code-ignoring-abi=true`
        // flag during build.
        versionCode = flutter.versionCode
        versionName = flutter.versionName
    }

    // Release key from the environment (the mobile-distribute workflow sets these
    // from secrets). Without ANDROID_KEYSTORE_PATH, release builds use the debug
    // key, so `flutter run --release` works locally.
    val releaseKeystore = System.getenv("ANDROID_KEYSTORE_PATH")
    signingConfigs {
        if (releaseKeystore != null) {
            create("release") {
                storeFile = file(releaseKeystore)
                storePassword = System.getenv("ANDROID_KEYSTORE_PASSWORD")
                keyAlias = System.getenv("ANDROID_KEY_ALIAS")
                keyPassword = System.getenv("ANDROID_KEY_PASSWORD")
            }
        }
    }

    buildTypes {
        release {
            signingConfig =
                signingConfigs.getByName(if (releaseKeystore != null) "release" else "debug")
        }
    }
}

kotlin {
    compilerOptions {
        jvmTarget = org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17
    }
}

flutter {
    source = "../.."
}

dependencies {
    coreLibraryDesugaring("com.android.tools:desugar_jdk_libs:2.1.4")
}
