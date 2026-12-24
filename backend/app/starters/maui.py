""".NET MAUI (Android) starter project and release workflow.

The app is signed by MSBuild during `dotnet publish` with the app's own upload key
(the officially documented MAUI signing properties), so no post-processing is needed.
"""

from xml.sax.saxutils import escape

from app.starters.common import (
    HEADER,
    SIGNING_ENV,
    SIGNING_SETUP,
    VERIFY_AND_UPLOAD,
    Look,
    identifier,
)

LABEL = ".NET MAUI"
TARGET_FRAMEWORK = "net10.0-android"


def files(package_id: str, app_name: str = "Android App", look: Look = Look()) -> dict[str, str]:
    ns = identifier(app_name, lower=False)
    title = escape(app_name)
    label = app_name.replace("\\", "\\\\").replace('"', '\\"')
    return {
        f"{ns}.csproj": f"""<Project Sdk="Microsoft.NET.Sdk">

  <PropertyGroup>
    <TargetFrameworks>{TARGET_FRAMEWORK}</TargetFrameworks>
    <OutputType>Exe</OutputType>
    <RootNamespace>{ns}</RootNamespace>
    <UseMaui>true</UseMaui>
    <SingleProject>true</SingleProject>
    <ImplicitUsings>enable</ImplicitUsings>
    <Nullable>enable</Nullable>

    <ApplicationTitle>{title}</ApplicationTitle>
    <ApplicationId>{package_id}</ApplicationId>
    <ApplicationDisplayVersion>1.0</ApplicationDisplayVersion>
    <ApplicationVersion>1</ApplicationVersion>
    <SupportedOSPlatformVersion>24.0</SupportedOSPlatformVersion>
  </PropertyGroup>

  <ItemGroup>
    <PackageReference Include="Microsoft.Maui.Controls" Version="$(MauiVersion)" />
  </ItemGroup>

</Project>
""",
        "MauiProgram.cs": f"""namespace {ns};

public static class MauiProgram
{{
    public static MauiApp CreateMauiApp()
    {{
        var builder = MauiApp.CreateBuilder();
        builder.UseMauiApp<App>();
        return builder.Build();
    }}
}}
""",
        "App.cs": f"""namespace {ns};

public class App : Application
{{
    protected override Window CreateWindow(IActivationState? activationState) =>
        new(new ContentPage
        {{
            Title = "{label}",
            BackgroundColor = Color.FromArgb("{look.background}"),
            Content = new Label
            {{
                Text = "{label}",
                TextColor = Color.FromArgb("{look.primary}"),
                FontSize = 20,
                HorizontalOptions = LayoutOptions.Center,
                VerticalOptions = LayoutOptions.Center,
            }},
        }});
}}
""",
        "Platforms/Android/MainActivity.cs": f"""using Android.App;
using Android.Content.PM;

namespace {ns};

[Activity(
    Theme = "@style/Maui.MainTheme.NoActionBar",
    MainLauncher = true,
    ConfigurationChanges = ConfigChanges.ScreenSize | ConfigChanges.Orientation | ConfigChanges.UiMode
        | ConfigChanges.ScreenLayout | ConfigChanges.SmallestScreenSize | ConfigChanges.Density)]
public class MainActivity : MauiAppCompatActivity
{{
}}
""",
        "Platforms/Android/MainApplication.cs": f"""using Android.App;
using Android.Runtime;

namespace {ns};

[Application]
public class MainApplication : MauiApplication
{{
    public MainApplication(IntPtr handle, JniHandleOwnership ownership)
        : base(handle, ownership)
    {{
    }}

    protected override MauiApp CreateMauiApp() => MauiProgram.CreateMauiApp();
}}
""",
        "Platforms/Android/AndroidManifest.xml": """<?xml version="1.0" encoding="utf-8"?>
<manifest xmlns:android="http://schemas.android.com/apk/res/android">
  <application android:allowBackup="false" android:supportsRtl="true" />
</manifest>
""",
        ".gitignore": """bin/
obj/
dist/
publish/
.vs/
*.user
*.jks
*.keystore
""",
    }


_PUBLISH = (
    'dotnet publish "$PROJECT" -f "$TFM" -c Release -o publish '
    '-p:AndroidPackageFormat={fmt} -p:AndroidKeyStore=true '
    '-p:AndroidSigningKeyStore="$AAF_SIGNING_STORE_FILE" '
    '-p:AndroidSigningKeyAlias="$AAF_SIGNING_KEY_ALIAS" '
    '-p:AndroidSigningKeyPass=env:AAF_SIGNING_KEY_PASSWORD '
    '-p:AndroidSigningStorePass=env:AAF_SIGNING_STORE_PASSWORD '
    '-p:AndroidSdkDirectory="$ANDROID_HOME" -p:JavaSdkDirectory="$JAVA_HOME"'
)


def workflow() -> str:
    return HEADER + """      - uses: actions/setup-dotnet@v4
        with:
          dotnet-version: '10.0.x'
      - name: Install MAUI Android workload
        run: dotnet workload install maui-android
""" + SIGNING_SETUP + """      - name: Prepare .NET MAUI project
        shell: bash
        run: |
          set -euo pipefail
          PROJECT="$(find . -maxdepth 4 -name '*.csproj' -not -path './publish/*' -exec grep -q '<UseMaui>true' {} \\; -exec grep -q 'net[0-9.]*-android' {} \\; -print | sort | head -n 1)"
          test -n "$PROJECT" || { echo "::error::No .NET MAUI project targeting Android found"; exit 1; }
          TFM="$(grep -o 'net[0-9.]*-android' "$PROJECT" | head -n 1)"
          test -n "$TFM" || { echo "::error::$PROJECT does not target Android"; exit 1; }
          echo "PROJECT=$PROJECT" >> "$GITHUB_ENV"
          echo "TFM=$TFM" >> "$GITHUB_ENV"
          dotnet build "$PROJECT" -t:InstallAndroidDependencies -f "$TFM" \\
            -p:AndroidSdkDirectory="$ANDROID_HOME" -p:JavaSdkDirectory="$JAVA_HOME" -p:AcceptAndroidSDKLicenses=True
      - name: Build APK
        if: inputs.build_type == 'apk'
""" + SIGNING_ENV + """        shell: bash
        run: |
          set -euo pipefail
          """ + _PUBLISH.format(fmt="apk") + """
          cp "$(find publish -name '*-Signed.apk' | head -n 1)" dist/app-release.apk
      - name: Build AAB
        if: inputs.build_type == 'aab'
""" + SIGNING_ENV + """        shell: bash
        run: |
          set -euo pipefail
          """ + _PUBLISH.format(fmt="aab") + """
          cp "$(find publish -name '*-Signed.aab' | head -n 1)" dist/app-release.aab
""" + VERIFY_AND_UPLOAD
