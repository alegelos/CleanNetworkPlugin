"""Deterministic source rendering for the single-module iOS User profile.

These functions return UTF-8 text keyed by relative POSIX paths. They do not
write projects, resolve dependencies, contact services or inspect a consumer.
Applying a plan and verifying the consumer remain local-agent responsibilities.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path, PurePosixPath
import re
from .inputs import identifier, relative_path, bundle_identifier


_TEMPLATES = Path(__file__).with_name("templates")
SDK_URL = "https://github.com/alegelos/iOSCleanNetwork.git"
SDK_VERSION = "1.0.4"


def _template(name: str, **values: str) -> str:
    result = (_TEMPLATES / name).read_text(encoding="utf-8")
    for key, value in values.items():
        result = result.replace("{{" + key + "}}", value)
    if re.search(r"\{\{[A-Z_]+\}\}", result):
        raise ValueError(f"Unexpanded template variable in {name}")
    return result


def render_feature(app_module: str, domain_dir: str, data_dir: str, test_dir: str) -> dict[str, str]:
    """Render Domain/Data and Xcode tests without creating presentation or DI.

    All production files belong to the existing ``app_module`` target. The
    caller must add the test JSON to its test bundle and wire the existing
    presentation to UserProviderProtocol after reviewing its actual behavior.
    """
    identifier(app_module, "app_module")
    domain_dir, data_dir, test_dir = map(relative_path, (domain_dir, data_dir, test_dir))
    paths = {
        f"{domain_dir}/Models/User.swift": "User.swift.tmpl",
        f"{domain_dir}/Providers/UserProviderProtocol.swift": "UserProviderProtocol.swift.tmpl",
        f"{data_dir}/APIs/UserAPI/UserAPISetup.swift": "UserAPISetup.swift.tmpl",
        f"{data_dir}/APIs/UserAPI/UserAPIProvider.swift": "UserAPIProvider.swift.tmpl",
        f"{data_dir}/APIs/UserAPI/Responses/UserResponse.swift": "UserResponse.swift.tmpl",
        f"{test_dir}/UserAPISetupTests.swift": "UserAPISetupTests.swift.tmpl",
        f"{test_dir}/UserAPIProviderTests.swift": "UserAPIProviderTests.swift.tmpl",
        f"{test_dir}/Support/UserAPISetup+Fixtures.swift": "UserAPISetup+Fixtures.swift.tmpl",
        f"{test_dir}/Support/StubNetworkSession.swift": "StubNetworkSession.swift.tmpl",
        f"{test_dir}/Support/UserProviderSpy.swift": "UserProviderSpy.swift.tmpl",
        f"{test_dir}/Support/UserProviderStub.swift": "UserProviderStub.swift.tmpl",
        f"{test_dir}/Resources/Users.json": "Users.json.tmpl",
    }
    return {path: _template(f"feature/{template}", APP_MODULE=app_module)
            for path, template in sorted(paths.items())}


def render_project(app_name: str, bundle_id: str) -> dict[str, str]:
    """Render a native SwiftUI Xcode app and deterministic Swift Testing target."""
    identifier(app_name, "app_name")
    bundle_identifier(bundle_id)

    test_name = f"{app_name}Tests"
    files = render_feature(app_name, f"{app_name}/Domain", f"{app_name}/Data", test_name)
    paths = {
        f"{app_name}/App/{app_name}App.swift": "App.swift.tmpl",
        f"{app_name}/App/AppConfiguration.swift": "AppConfiguration.swift.tmpl",
        f"{app_name}/App/AppDependencies.swift": "AppDependencies.swift.tmpl",
        f"{app_name}/Data/Demo/FixtureUserProvider.swift": "FixtureUserProvider.swift.tmpl",
        f"{app_name}/Presentation/Users/UsersViewModel.swift": "UsersViewModel.swift.tmpl",
        f"{app_name}/Presentation/Users/UsersView.swift": "UsersView.swift.tmpl",
        f"{test_name}/UsersViewModelTests.swift": "UsersViewModelTests.swift.tmpl",
        f"{test_name}/AppConfigurationTests.swift": "AppConfigurationTests.swift.tmpl",
        "README.md": "README.md.tmpl",
    }
    files.update({path: _template(f"app/{template}", APP_NAME=app_name, APP_MODULE=app_name)
                  for path, template in paths.items()})
    files[f"{app_name}/Resources/Users.json"] = _template("feature/Users.json.tmpl")
    files[f"{app_name}.xcodeproj/project.pbxproj"] = _project_file(app_name, bundle_id, files)
    files[f"{app_name}.xcodeproj/xcshareddata/xcschemes/{app_name}.xcscheme"] = _scheme(app_name)
    files[f"{app_name}.xcodeproj/project.xcworkspace/contents.xcworkspacedata"] = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<Workspace version="1.0"><FileRef location="self:"/></Workspace>\n'
    )
    files[".gitignore"] = ".DS_Store\nDerivedData/\nbuild/\nxcuserdata/\n*.xcuserstate\n"
    return dict(sorted(files.items()))


class _Ref(str):
    """An unquoted object reference in Xcode's OpenStep property list."""


def _id(key: str) -> _Ref:
    return _Ref(hashlib.sha256(key.encode("utf-8")).hexdigest()[:24].upper())


def _plist(value: object, depth: int = 0) -> str:
    if isinstance(value, _Ref):
        return value
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, int):
        return str(value)
    indent = "\t" * depth
    if isinstance(value, list):
        return "(\n" + "".join(f"{indent}\t{_plist(item, depth + 1)},\n" for item in value) + indent + ")"
    if isinstance(value, dict):
        return "{\n" + "".join(
            f"{indent}\t{_plist(key, depth + 1)} = {_plist(item, depth + 1)};\n"
            for key, item in value.items()
        ) + indent + "}"
    raise TypeError(f"Cannot encode {type(value)} in an Xcode project")


def _project_file(app_name: str, bundle_id: str, files: dict[str, str]) -> str:
    """Create explicit groups, build phases, products and package references."""
    test_name = f"{app_name}Tests"
    objects: dict[_Ref, dict] = {}

    def add(key: str, isa: str, **properties: object) -> _Ref:
        reference = _id(key)
        if reference in objects:
            raise ValueError(f"Duplicate project object: {key}")
        objects[reference] = {"isa": isa, **properties}
        return reference

    app_target, test_target = _id("target:app"), _id("target:tests")
    app_product = add("product:app", "PBXFileReference", explicitFileType="wrapper.application",
                      includeInIndex=0, path=f"{app_name}.app", sourceTree="BUILT_PRODUCTS_DIR")
    test_product = add("product:tests", "PBXFileReference", explicitFileType="wrapper.cfbundle",
                       includeInIndex=0, path=f"{test_name}.xctest", sourceTree="BUILT_PRODUCTS_DIR")
    package = add("package:sdk", "XCRemoteSwiftPackageReference", repositoryURL=SDK_URL,
                  requirement={"kind": "exactVersion", "version": SDK_VERSION})
    source_files: dict[str, list[_Ref]] = {app_name: [], test_name: []}
    resources: dict[str, list[_Ref]] = {app_name: [], test_name: []}
    children: dict[str, list[_Ref]] = {"": []}

    def ensure_group(path: str) -> None:
        if path in children:
            return
        parent = str(PurePosixPath(path).parent)
        parent = "" if parent == "." else parent
        ensure_group(parent)
        children[path] = []
        children[parent].append(_id(f"group:{path}"))

    for path in sorted(files):
        parts = PurePosixPath(path).parts
        if parts[0] not in source_files:
            continue
        owner = parts[0]
        directory = str(PurePosixPath(path).parent)
        ensure_group(directory)
        file_type = "sourcecode.swift" if path.endswith(".swift") else "text.json"
        file_ref = add(f"file:{path}", "PBXFileReference", lastKnownFileType=file_type,
                       path=parts[-1], sourceTree="<group>")
        children[directory].append(file_ref)
        build_ref = add(f"build:{path}", "PBXBuildFile", fileRef=file_ref)
        (source_files if path.endswith(".swift") else resources)[owner].append(build_ref)

    # Synthetic groups must not share the namespace used by source directories.
    products = add("virtual-group:products", "PBXGroup", children=[app_product, test_product],
                   name="Products", sourceTree="<group>")
    children[""].append(products)
    readme = add("file:README", "PBXFileReference", lastKnownFileType="net.daringfireball.markdown",
                 path="README.md", sourceTree="<group>")
    children[""].append(readme)
    for directory, members in sorted(children.items()):
        properties = {"children": members, "sourceTree": "<group>"}
        if directory:
            properties["path"] = PurePosixPath(directory).name
        add(f"group:{directory}", "PBXGroup", **properties)

    phases: dict[str, list[_Ref]] = {}
    package_products: dict[str, list[_Ref]] = {}
    for owner, kind in ((app_name, "app"), (test_name, "tests")):
        # The testing product already depends on the runtime. Linking both
        # products into hosted tests can load duplicate runtime type metadata.
        linked = ["iOSCleanNetwork"] if kind == "app" else ["iOSCleanNetworkTesting"]
        package_products[owner] = []
        frameworks = []
        for product in linked:
            reference = add(f"package-product:{kind}:{product}", "XCSwiftPackageProductDependency",
                            package=package, productName=product)
            package_products[owner].append(reference)
            frameworks.append(add(f"package-link:{kind}:{product}", "PBXBuildFile", productRef=reference))
        phases[owner] = [
            add(f"phase:{kind}:sources", "PBXSourcesBuildPhase", buildActionMask=2147483647,
                files=source_files[owner], runOnlyForDeploymentPostprocessing=0),
            add(f"phase:{kind}:frameworks", "PBXFrameworksBuildPhase", buildActionMask=2147483647,
                files=frameworks, runOnlyForDeploymentPostprocessing=0),
            add(f"phase:{kind}:resources", "PBXResourcesBuildPhase", buildActionMask=2147483647,
                files=resources[owner], runOnlyForDeploymentPostprocessing=0),
        ]

    def configurations(kind: str, settings: dict[str, object]) -> _Ref:
        configurations = []
        for name in ("Debug", "Release"):
            options = dict(settings)
            if kind == "project":
                options.update({
                    "DEBUG_INFORMATION_FORMAT": "dwarf" if name == "Debug" else "dwarf-with-dsym",
                    "SWIFT_OPTIMIZATION_LEVEL": "-Onone" if name == "Debug" else "-O",
                })
                if name == "Debug":
                    options.update({"ENABLE_TESTABILITY": "YES", "ONLY_ACTIVE_ARCH": "YES",
                                    "SWIFT_ACTIVE_COMPILATION_CONDITIONS": "DEBUG $(inherited)"})
            configurations.append(add(f"configuration:{kind}:{name}", "XCBuildConfiguration",
                                      buildSettings=options, name=name))
        return add(f"configurations:{kind}", "XCConfigurationList", buildConfigurations=configurations,
                   defaultConfigurationIsVisible=0, defaultConfigurationName="Release")

    project_configuration = configurations("project", {
        "ALWAYS_SEARCH_USER_PATHS": "NO", "CLANG_ENABLE_MODULES": "YES",
        "CLANG_ENABLE_OBJC_ARC": "YES", "COPY_PHASE_STRIP": "NO",
        "IPHONEOS_DEPLOYMENT_TARGET": "17.0", "SDKROOT": "iphoneos",
        "SWIFT_VERSION": "6.0", "SWIFT_STRICT_CONCURRENCY": "complete",
        "SWIFT_APPROACHABLE_CONCURRENCY": "NO",
    })
    common = {"CODE_SIGN_STYLE": "Automatic", "CURRENT_PROJECT_VERSION": "1",
              "GENERATE_INFOPLIST_FILE": "YES", "MARKETING_VERSION": "1.0",
              "PRODUCT_NAME": "$(TARGET_NAME)", "SUPPORTED_PLATFORMS": "iphoneos iphonesimulator",
              "SUPPORTS_MACCATALYST": "NO", "TARGETED_DEVICE_FAMILY": "1,2"}
    app_configuration = configurations("app", {
        **common, "PRODUCT_BUNDLE_IDENTIFIER": bundle_id,
        "INFOPLIST_KEY_UIApplicationSceneManifest_Generation": "YES",
        "INFOPLIST_KEY_UILaunchScreen_Generation": "YES",
        "INFOPLIST_KEY_UISupportedInterfaceOrientations": (
            "UIInterfaceOrientationPortrait UIInterfaceOrientationLandscapeLeft UIInterfaceOrientationLandscapeRight"),
        "INFOPLIST_KEY_UISupportedInterfaceOrientations_iPad": (
            "UIInterfaceOrientationPortrait UIInterfaceOrientationPortraitUpsideDown "
            "UIInterfaceOrientationLandscapeLeft UIInterfaceOrientationLandscapeRight"),
        "LD_RUNPATH_SEARCH_PATHS": ["$(inherited)", "@executable_path/Frameworks"],
    })
    test_configuration = configurations("tests", {
        **common, "PRODUCT_BUNDLE_IDENTIFIER": f"{bundle_id}.tests",
        "BUNDLE_LOADER": "$(TEST_HOST)",
        "TEST_HOST": f"$(BUILT_PRODUCTS_DIR)/{app_name}.app/$(BUNDLE_EXECUTABLE_FOLDER_PATH)/{app_name}",
        "TEST_TARGET_NAME": app_name,
        "LD_RUNPATH_SEARCH_PATHS": ["$(inherited)", "@executable_path/Frameworks", "@loader_path/Frameworks"],
    })
    proxy = add("proxy:app", "PBXContainerItemProxy", containerPortal=_id("project"), proxyType=1,
                remoteGlobalIDString=app_target, remoteInfo=app_name)
    dependency = add("dependency:app", "PBXTargetDependency", target=app_target, targetProxy=proxy)
    add("target:app", "PBXNativeTarget", buildConfigurationList=app_configuration,
        buildPhases=phases[app_name], buildRules=[], dependencies=[], name=app_name,
        packageProductDependencies=package_products[app_name], productName=app_name,
        productReference=app_product, productType="com.apple.product-type.application")
    add("target:tests", "PBXNativeTarget", buildConfigurationList=test_configuration,
        buildPhases=phases[test_name], buildRules=[], dependencies=[dependency], name=test_name,
        packageProductDependencies=package_products[test_name], productName=test_name,
        productReference=test_product, productType="com.apple.product-type.bundle.unit-test")
    add("project", "PBXProject", attributes={
        "BuildIndependentTargetsInParallel": "YES", "LastSwiftUpdateCheck": "2600",
        "LastUpgradeCheck": "2600", "TargetAttributes": {
            app_target: {"CreatedOnToolsVersion": "26.0"},
            test_target: {"CreatedOnToolsVersion": "26.0", "TestTargetID": app_target},
        },
    }, buildConfigurationList=project_configuration, compatibilityVersion="Xcode 14.0",
        developmentRegion="en", hasScannedForEncodings=0, knownRegions=["en", "Base"],
        mainGroup=_id("group:"), packageReferences=[package], productRefGroup=products,
        projectDirPath="", projectRoot="", targets=[app_target, test_target])
    return "// !$*UTF8*$!\n" + _plist({
        "archiveVersion": 1, "classes": {}, "objectVersion": 56,
        "objects": objects, "rootObject": _id("project"),
    }) + "\n"


def _scheme(app_name: str) -> str:
    def reference(kind: str, name: str, extension: str) -> str:
        return (f'<BuildableReference BuildableIdentifier="primary" BlueprintIdentifier="{_id(f"target:{kind}")}" '
                f'BuildableName="{name}.{extension}" BlueprintName="{name}" '
                f'ReferencedContainer="container:{app_name}.xcodeproj"/>')

    app = reference("app", app_name, "app")
    tests = reference("tests", f"{app_name}Tests", "xctest")
    return f'''<?xml version="1.0" encoding="UTF-8"?>
<Scheme LastUpgradeVersion="2600" version="1.3">
  <BuildAction parallelizeBuildables="YES" buildImplicitDependencies="YES">
    <BuildActionEntries>
      <BuildActionEntry buildForTesting="YES" buildForRunning="YES" buildForProfiling="YES" buildForArchiving="YES" buildForAnalyzing="YES">
        {app}
      </BuildActionEntry>
    </BuildActionEntries>
  </BuildAction>
  <TestAction buildConfiguration="Debug" selectedDebuggerIdentifier="Xcode.DebuggerFoundation.Debugger.LLDB" selectedLauncherIdentifier="Xcode.IDEFoundation.Launcher.LLDB" shouldUseLaunchSchemeArgsEnv="NO">
    <Testables><TestableReference skipped="NO">{tests}</TestableReference></Testables>
  </TestAction>
  <LaunchAction buildConfiguration="Debug" selectedDebuggerIdentifier="Xcode.DebuggerFoundation.Debugger.LLDB" selectedLauncherIdentifier="Xcode.IDEFoundation.Launcher.LLDB" launchStyle="0" useCustomWorkingDirectory="NO" ignoresPersistentStateOnLaunch="NO" debugDocumentVersioning="YES" debugServiceExtension="internal" allowLocationSimulation="YES">
    <BuildableProductRunnable runnableDebuggingMode="0">{app}</BuildableProductRunnable>
  </LaunchAction>
  <ProfileAction buildConfiguration="Release" shouldUseLaunchSchemeArgsEnv="YES" savedToolIdentifier="" useCustomWorkingDirectory="NO" debugDocumentVersioning="YES">
    <BuildableProductRunnable runnableDebuggingMode="0">{app}</BuildableProductRunnable>
  </ProfileAction>
  <AnalyzeAction buildConfiguration="Debug"/>
  <ArchiveAction buildConfiguration="Release" revealArchiveInOrganizer="YES"/>
</Scheme>
'''
