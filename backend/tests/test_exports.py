from __future__ import annotations

import io
import zipfile

from app.routers.exports import (
    ExportRequest,
    _is_visual_asset,
    _sanitized_source_archive,
    _source_facts,
)


def _source_zip() -> bytes:
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        archive.writestr("sample-main/app/build.gradle.kts", 'plugins { id("com.android.application") }\ndependencies { implementation("androidx.core:core-ktx:1.13.1") }')
        archive.writestr("sample-main/app/src/main/AndroidManifest.xml", '<manifest xmlns:android="http://schemas.android.com/apk/res/android"><uses-permission android:name="android.permission.INTERNET" /></manifest>')
        archive.writestr("sample-main/app/src/main/res/mipmap-hdpi/ic_launcher.png", b"fake-image")
        archive.writestr("sample-main/.env", "SECRET=do-not-export")
        archive.writestr("sample-main/signing/release.jks", "private-key")
        archive.writestr("sample-main/README.md", "source")
    return output.getvalue()


def test_source_inventory_detects_android_files_and_visual_assets() -> None:
    facts = _source_facts(_source_zip())
    assert "Android Gradle project" in facts["technologies"]
    assert "android.permission.INTERNET" in facts["permissions"]
    assert any("ic_launcher.png" in item for item in facts["image_assets"])
    assert any("build.gradle.kts" in item for item in facts["build_files"])


def test_source_archive_excludes_common_secrets_and_keystores() -> None:
    safe, excluded = _sanitized_source_archive(_source_zip())
    assert any(item.endswith(".env") for item in excluded)
    assert any(item.endswith(".jks") for item in excluded)
    with zipfile.ZipFile(io.BytesIO(safe)) as archive:
        names = archive.namelist()
    assert not any(name.endswith((".env", ".jks")) for name in names)
    assert any(name.endswith("README.md") for name in names)


def test_complete_export_accepts_empty_asset_selection() -> None:
    request = ExportRequest(passphrase="correct horse battery staple", complete_package=True)
    assert request.complete_package is True
    assert request.assets == []


def test_client_signing_export_options_are_supported() -> None:
    request = ExportRequest(assets=["client_signing_package", "signing_pkcs12"])
    assert request.assets == ["client_signing_package", "signing_pkcs12"]



def test_visual_asset_filter_includes_android_xml_launcher_icons() -> None:
    from pathlib import PurePosixPath

    assert _is_visual_asset(PurePosixPath("repo/app/src/main/res/mipmap-anydpi-v26/ic_launcher.xml"))
    assert _is_visual_asset(PurePosixPath("repo/app/src/main/res/drawable/ic_launcher_background.xml"))
    assert _is_visual_asset(PurePosixPath("repo/fastlane/metadata/android/en-US/images/phoneScreenshots/1.png"))
    assert not _is_visual_asset(PurePosixPath("repo/app/src/main/res/layout/activity_main.xml"))
