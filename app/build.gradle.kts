plugins {
    id("com.android.application")
    id("com.chaquo.python")
}

android {
    namespace = "com.daberia.connect"
    compileSdk = 36

    defaultConfig {
        applicationId = "com.daberia.connect"
        minSdk = 26
        targetSdk = 36
        versionCode = 2
        versionName = "1.1.0"
        testInstrumentationRunner = "android.test.InstrumentationTestRunner"
        ndk {
            abiFilters += listOf("armeabi-v7a", "arm64-v8a", "x86_64")
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    buildTypes {
        release {
            isMinifyEnabled = false
        }
    }

    testOptions {
        unitTests.isReturnDefaultValues = true
    }
}

chaquopy {
    defaultConfig {
        version = "3.11"
    }
}

dependencies {
    testImplementation("junit:junit:4.13.2")
}
