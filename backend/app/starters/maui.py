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
from app.starters.scaffold import plan, screen_note

LABEL = ".NET MAUI"
TARGET_FRAMEWORK = "net10.0-android"


def files(package_id: str, app_name: str = "Android App", look: Look = Look(),
          spec: dict | None = None) -> dict[str, str]:
    if spec is not None:
        return _spec_files(package_id, app_name, spec)
    return _legacy_files(package_id, app_name, look)


def _cs(text: str) -> str:
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _spec_files(package_id: str, app_name: str, spec: dict) -> dict[str, str]:
    p = plan(spec, "maui")
    ns = identifier(app_name, lower=False)
    light = p["light"] or p["dark"]
    dark = p["dark"] or light
    t, shape = p["typography"], p["shape"]
    refs = "".join(
        f'    <PackageReference Include="{pkg["name"]}" Version="{pkg["version"]}" /> <!-- {pkg["dependency"]} in spec/TECH_STACK.md -->\n'
        for pkg in p["packages"])
    perms = "".join(f'  <uses-permission android:name="{name}" />\n' for name in p["permissions"])
    color_props = "\n".join(
        f"    public static readonly Color {''.join(w.capitalize() for w in k.split('_'))}Light = Color.FromArgb({_cs(light[k])});\n"
        f"    public static readonly Color {''.join(w.capitalize() for w in k.split('_'))}Dark = Color.FromArgb({_cs(dark[k])});"
        for k in ("primary", "on_primary", "background", "on_background", "surface", "on_surface", "on_surface_muted", "outline"))
    theme = {"system": "AppTheme.Unspecified", "light_only": "AppTheme.Light", "dark_only": "AppTheme.Dark"}[p["theme_mode"]]
    screens = ",\n".join(
        f"        new({_cs(s['id'])}, {_cs(s['title'])}, {_cs(s['purpose'] + ' ' + screen_note(s))})" for s in p["screens"])
    return {
        f"{ns}.csproj": f"""<Project Sdk="Microsoft.NET.Sdk">

  <!-- SDK levels and versions: spec/RELEASE.md. Packages: spec/TECH_STACK.md. -->
  <PropertyGroup>
    <TargetFrameworks>{TARGET_FRAMEWORK}</TargetFrameworks>
    <OutputType>Exe</OutputType>
    <RootNamespace>{ns}</RootNamespace>
    <UseMaui>true</UseMaui>
    <SingleProject>true</SingleProject>
    <ImplicitUsings>enable</ImplicitUsings>
    <Nullable>enable</Nullable>

    <ApplicationTitle>{escape(app_name)}</ApplicationTitle>
    <ApplicationId>{package_id}</ApplicationId>
    <ApplicationDisplayVersion>{spec["release"]["version_name"]}</ApplicationDisplayVersion>
    <ApplicationVersion>{spec["release"]["version_code"]}</ApplicationVersion>
    <SupportedOSPlatformVersion>{p["min_sdk"]}.0</SupportedOSPlatformVersion>
  </PropertyGroup>

  <ItemGroup>
    <PackageReference Include="Microsoft.Maui.Controls" Version="$(MauiVersion)" />
{refs}  </ItemGroup>

</Project>
""",
        "Theme/Tokens.cs": f"""// Generated from spec/DESIGN_SYSTEM.md for {app_name}. Change the specification first.
namespace {ns}.Theme;

public static class Tokens
{{
{color_props}

    public const double RadiusSmall = {shape["radius_small"]};
    public const double RadiusMedium = {shape["radius_medium"]};
    public const double RadiusLarge = {shape["radius_large"]};
    public const double Space = {p["spacing"]["unit"]};
    public const double TouchTarget = {p["touch"]};
    public const double TextBody = {t["sizes"]["body"]};
    public const double TextTitle = {t["sizes"]["title"]};
    public const double TextHeadline = {t["sizes"]["headline"]};
    public const bool BoldHeadings = {"true" if t["weights"]["heading"] >= 600 else "false"};
    public const AppTheme Mode = {theme};
}}
""",
        "Screens.cs": f"""// Screens from spec/APP_SPEC.md. Each is a placeholder until its features are built.
using {ns}.Theme;

namespace {ns};

public record ScreenInfo(string Id, string Title, string Note);

public static class Screens
{{
    public static readonly ScreenInfo[] All =
    [
{screens}
    ];

    public const int TopLevel = {len(p["top"])};
    public const string Navigation = "{p["navigation"]}";
}}

public class PlaceholderPage : ContentPage
{{
    public PlaceholderPage(ScreenInfo info)
    {{
        Title = info.Title;
        this.SetAppThemeColor(BackgroundColorProperty, Tokens.BackgroundLight, Tokens.BackgroundDark);
        var title = new Label {{ Text = info.Title, FontSize = Tokens.TextTitle, FontAttributes = Tokens.BoldHeadings ? FontAttributes.Bold : FontAttributes.None }};
        title.SetAppThemeColor(Label.TextColorProperty, Tokens.OnSurfaceLight, Tokens.OnSurfaceDark);
        var note = new Label {{ Text = info.Note, FontSize = Tokens.TextBody, Margin = new Thickness(0, Tokens.Space, 0, 0) }};
        note.SetAppThemeColor(Label.TextColorProperty, Tokens.OnSurfaceMutedLight, Tokens.OnSurfaceMutedDark);
        var card = new Border
        {{
            Padding = Tokens.Space * 2,
            StrokeThickness = 0,
            StrokeShape = new Microsoft.Maui.Controls.Shapes.RoundRectangle {{ CornerRadius = Tokens.RadiusLarge }},
            Content = new VerticalStackLayout {{ Children = {{ title, note }} }},
        }};
        card.SetAppThemeColor(BackgroundColorProperty, Tokens.SurfaceLight, Tokens.SurfaceDark);
        Content = new ScrollView {{ Content = new VerticalStackLayout {{ Padding = Tokens.Space * 2, Children = {{ card }} }} }};
    }}
}}

public class HomeListPage : ContentPage
{{
    public HomeListPage(string appName)
    {{
        Title = appName;
        this.SetAppThemeColor(BackgroundColorProperty, Tokens.BackgroundLight, Tokens.BackgroundDark);
        var list = new VerticalStackLayout {{ Padding = Tokens.Space * 2, Spacing = Tokens.Space }};
        foreach (var info in Screens.All)
        {{
            var row = new Button {{ Text = info.Title, MinimumHeightRequest = Tokens.TouchTarget, CornerRadius = (int)Tokens.RadiusMedium, FontSize = Tokens.TextBody }};
            row.SetAppThemeColor(Button.BackgroundColorProperty, Tokens.SurfaceLight, Tokens.SurfaceDark);
            row.SetAppThemeColor(Button.TextColorProperty, Tokens.OnSurfaceLight, Tokens.OnSurfaceDark);
            row.Clicked += async (_, _) => await Navigation.PushAsync(new PlaceholderPage(info));
            list.Children.Add(row);
        }}
        Content = new ScrollView {{ Content = list }};
    }}
}}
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
        "App.cs": f"""// Generated from spec/ for {app_name}. Navigation: {p["navigation"]} (spec/ARCHITECTURE.md ADR-03).
using {ns}.Theme;

namespace {ns};

public class App : Application
{{
    public App()
    {{
        UserAppTheme = Tokens.Mode;
    }}

    protected override Window CreateWindow(IActivationState? activationState) => new(Root());

    private static Page Root()
    {{
        switch (Screens.Navigation)
        {{
            case "home_list":
                return new NavigationPage(new HomeListPage({_cs(app_name)}));
            case "single":
                return new NavigationPage(new PlaceholderPage(Screens.All[0]));
        }}
        var shell = new Shell {{ FlyoutBehavior = Screens.Navigation == "drawer" ? FlyoutBehavior.Flyout : FlyoutBehavior.Disabled }};
        shell.SetAppThemeColor(Shell.BackgroundColorProperty, Tokens.PrimaryLight, Tokens.PrimaryDark);
        shell.SetAppThemeColor(Shell.ForegroundColorProperty, Tokens.OnPrimaryLight, Tokens.OnPrimaryDark);
        shell.SetAppThemeColor(Shell.TitleColorProperty, Tokens.OnPrimaryLight, Tokens.OnPrimaryDark);
        if (Screens.Navigation == "drawer")
        {{
            foreach (var info in Screens.All)
            {{
                var item = new FlyoutItem {{ Title = info.Title }};
                item.Items.Add(new ShellContent {{ Title = info.Title, ContentTemplate = new DataTemplate(() => new PlaceholderPage(info)) }});
                shell.Items.Add(item);
            }}
        }}
        else
        {{
            var tabs = new TabBar();
            foreach (var info in Screens.All.Take(Screens.TopLevel))
            {{
                tabs.Items.Add(new ShellContent {{ Title = info.Title, ContentTemplate = new DataTemplate(() => new PlaceholderPage(info)) }});
            }}
            shell.Items.Add(tabs);
        }}
        return shell;
    }}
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
        "Platforms/Android/Resources/values/colors.xml": f"""<?xml version="1.0" encoding="utf-8"?>
<!-- This app's colours (spec/DESIGN_SYSTEM.md), replacing MAUI's default purple. -->
<resources>
  <color name="colorPrimary">{light["primary"]}</color>
  <color name="colorPrimaryDark">{light["background"]}</color>
  <color name="colorAccent">{light["secondary"]}</color>
</resources>
""",
        "Platforms/Android/AndroidManifest.xml": f"""<?xml version="1.0" encoding="utf-8"?>
<!-- Permissions: exactly the register in spec/SECURITY_PRIVACY.md. -->
<manifest xmlns:android="http://schemas.android.com/apk/res/android">
  <application android:allowBackup="false" android:supportsRtl="true" />
{perms}</manifest>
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


def _legacy_files(package_id: str, app_name: str, look: Look) -> dict[str, str]:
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
