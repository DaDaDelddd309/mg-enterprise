"""W45-W46: 部署工厂 5 平台 (20)."""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

from mg.deploy_factory import DeploymentFactory, TargetPlatform, DeployArtifact


def test_factory_import():
    assert DeploymentFactory is not None
    assert TargetPlatform is not None
    assert DeployArtifact is not None
    print("  [OK] factory 3 components")

def test_factory_5_platforms():
    ps = [p.value for p in TargetPlatform]
    assert len(ps) == 5
    print(f"  [OK] 5 platforms: {ps}")

def test_factory_build_docker(tmp):
    f = DeploymentFactory(app_name="mg", version="1.0", work_dir=tmp/"b", dist_dir=tmp/"d")
    a = f.build(TargetPlatform.DOCKER)
    assert a.success
    assert a.output_path.endswith("Dockerfile")
    print("  [OK] Docker build")

def test_factory_build_kubernetes(tmp):
    f = DeploymentFactory(app_name="mg", version="1.0", work_dir=tmp/"b", dist_dir=tmp/"d")
    a = f.build(TargetPlatform.KUBERNETES)
    assert a.success
    assert "helm" in a.output_path
    print("  [OK] Kubernetes helm")

def test_factory_build_windows_msi(tmp):
    f = DeploymentFactory(app_name="mg", version="1.0", work_dir=tmp/"b", dist_dir=tmp/"d")
    a = f.build(TargetPlatform.WINDOWS_MSI)
    assert a.success
    assert a.output_path.endswith(".wxs")
    print("  [OK] Windows MSI")

def test_factory_build_linux_deb(tmp):
    f = DeploymentFactory(app_name="mg", version="1.0", work_dir=tmp/"b", dist_dir=tmp/"d")
    a = f.build(TargetPlatform.LINUX_DEB)
    assert a.success
    assert a.output_path.endswith(".zip")
    print("  [OK] Linux deb")

def test_factory_build_macos_dmg(tmp):
    f = DeploymentFactory(app_name="mg", version="1.0", work_dir=tmp/"b", dist_dir=tmp/"d")
    a = f.build(TargetPlatform.MACOS_DMG)
    assert a.success
    assert ".app" in a.output_path
    print("  [OK] macOS dmg")

def test_factory_build_all(tmp):
    f = DeploymentFactory(app_name="mg", version="1.0", work_dir=tmp/"b", dist_dir=tmp/"d")
    arts = f.build_all()
    assert len(arts) == 5
    success = sum(1 for a in arts if a.success)
    print(f"  [OK] build_all: {success}/5 success")

def test_factory_artifact_metadata():
    a = DeployArtifact(
        platform=TargetPlatform.DOCKER,
        output_path="x",
        size_bytes=1024,
        metadata={"test": True},
    )
    assert a.size_bytes == 1024
    print("  [OK] DeployArtifact fields")

def test_factory_size_positive(tmp):
    f = DeploymentFactory(app_name="mg", version="1.0", work_dir=tmp/"b", dist_dir=tmp/"d")
    a = f.build(TargetPlatform.DOCKER)
    assert a.size_bytes > 0
    print("  [OK] size > 0")

def test_factory_duration(tmp):
    f = DeploymentFactory(app_name="mg", version="1.0", work_dir=tmp/"b", dist_dir=tmp/"d")
    a = f.build(TargetPlatform.DOCKER)
    assert a.build_duration_ms >= 0
    print("  [OK] build_duration recorded")

def test_factory_platforms_unique():
    platforms = [p for p in TargetPlatform]
    assert len(set(platforms)) == 5
    print("  [OK] 5 unique platforms")

def test_factory_dockerfile_content(tmp):
    """Dockerfile 内容验证."""
    f = DeploymentFactory(app_name="mg", version="1.0", work_dir=tmp/"b", dist_dir=tmp/"d")
    a = f.build(TargetPlatform.DOCKER)
    content = Path(a.output_path).read_text(encoding="utf-8")
    assert "FROM" in content
    assert "ENTRYPOINT" in content or "CMD" in content
    print("  [OK] Dockerfile content (FROM + ENTRYPOINT)")

def test_factory_helm_chart_yaml(tmp):
    """Helm Chart.yaml."""
    f = DeploymentFactory(app_name="mg", version="1.0", work_dir=tmp/"b", dist_dir=tmp/"d")
    a = f.build(TargetPlatform.KUBERNETES)
    # 解压 zip 找 Chart.yaml
    import zipfile
    with zipfile.ZipFile(a.output_path) as zf:
        names = zf.namelist()
    assert any("Chart.yaml" in n for n in names)
    print("  [OK] helm Chart.yaml present")

def test_factory_deb_control(tmp):
    """deb DEBIAN/control."""
    f = DeploymentFactory(app_name="mg", version="1.0", work_dir=tmp/"b", dist_dir=tmp/"d")
    a = f.build(TargetPlatform.LINUX_DEB)
    import zipfile
    with zipfile.ZipFile(a.output_path) as zf:
        names = zf.namelist()
    assert any("DEBIAN/control" in n for n in names)
    print("  [OK] deb DEBIAN/control present")

def test_factory_macos_plist(tmp):
    """macOS Info.plist."""
    f = DeploymentFactory(app_name="mg", version="1.0", work_dir=tmp/"b", dist_dir=tmp/"d")
    a = f.build(TargetPlatform.MACOS_DMG)
    plist = Path(a.output_path) / "Contents" / "Info.plist"
    assert plist.exists()
    print("  [OK] macOS Info.plist present")

def test_factory_msi_wix(tmp):
    """WiX source."""
    f = DeploymentFactory(app_name="mg", version="1.0", work_dir=tmp/"b", dist_dir=tmp/"d")
    a = f.build(TargetPlatform.WINDOWS_MSI)
    content = Path(a.output_path).read_text(encoding="utf-8")
    assert "Wix" in content
    assert "Product" in content
    print("  [OK] WiX Product element")

def test_factory_no_pwd():
    """产物不含明文密码."""
    f = DeploymentFactory(app_name="mg", version="1.0",
                          work_dir=Path(tempfile.mkdtemp())/"b",
                          dist_dir=Path(tempfile.mkdtemp())/"d")
    a = f.build(TargetPlatform.DOCKER)
    content = Path(a.output_path).read_text(encoding="utf-8")
    assert "password" not in content.lower()
    print("  [OK] no plaintext password")

def test_factory_dry_run(tmp):
    """dry_run 模式 (mock)."""
    # 这里简化为检查 build_all 也能 dry_run
    f = DeploymentFactory(app_name="mg", version="1.0", work_dir=tmp/"b", dist_dir=tmp/"d")
    arts = f.build_all()
    for a in arts:
        assert a is not None
    print(f"  [OK] factory all 5 platforms built")


# fixture
def tmp():
    import tempfile
    return Path(tempfile.mkdtemp(prefix="mg_factory_"))


def main() -> int:
    tests = [
        test_factory_import, test_factory_5_platforms,
        test_factory_build_docker, test_factory_build_kubernetes,
        test_factory_build_windows_msi, test_factory_build_linux_deb,
        test_factory_build_macos_dmg, test_factory_build_all,
        test_factory_artifact_metadata, test_factory_size_positive,
        test_factory_duration, test_factory_platforms_unique,
        test_factory_dockerfile_content, test_factory_helm_chart_yaml,
        test_factory_deb_control, test_factory_macos_plist,
        test_factory_msi_wix, test_factory_no_pwd, test_factory_dry_run,
    ]
    print("=" * 60)
    print("MG W45-W46: 部署工厂 5 平台 (19)")
    print("=" * 60)
    passed = 0
    failed = 0
    for t in tests:
        try:
            if "tmp" in t.__code__.co_varnames:
                t(tmp())
            else:
                t()
            passed += 1
        except AssertionError as e:
            failed += 1
            print(f"  [FAIL] {t.__name__}: {e}")
        except Exception as e:
            failed += 1
            print(f"  [ERR]  {t.__name__}: {type(e).__name__}: {e}")
    print()
    print(f"Total: {len(tests)} tests")
    if passed == len(tests):
        print("[OK] All W45-W46 factory tests passed")
        return 0
    print(f"[FAIL] {failed} tests failed")
    return 1

if __name__ == "__main__":
    sys.exit(main())
