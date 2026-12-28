#!/usr/bin/env python3
"""
export_public_github.py v2.4.0 -- Allowlist-only sanitized public GitHub
exporter for Jeff-Dauber/Open-Firmware-Crawler.

Copies ONLY explicitly allowlisted original OFC source, Forth, patch, config,
and markdown documentation files into a clean orphan export tree, sanitizes
local host paths and board-unique identifiers, strips internal training blocks,
rewrites moved relative Markdown links (unwrapping excluded binary captures),
emits LF-enforced .gitattributes, enforces strict secret/copyright/binary/
broken-link gates, and generates SHA256SUMS.txt.

Never modifies the working repository or pushes to any remote.
"""

from __future__ import annotations

import argparse
import ctypes
from ctypes import wintypes
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Dict, List, Set, Tuple

VERSION = "2.4.0"
REPO_ROOT = Path(__file__).resolve().parent.parent

FORBIDDEN_EXTS = {
    ".dmg", ".iso", ".bin", ".rom", ".kext", ".pdf", ".pt",
    ".exe", ".dat", ".dylib", ".gz", ".tgz", ".zip", ".wav", ".o", ".a", ".so",
}
MAX_FILE_BYTES = 2 * 1024 * 1024

REQUIRED_LEGAL = (
    "LICENSE",
    "PRIVACY.md",
    "EULA.md",
    "THIRD_PARTY_NOTICES.md",
    "README.md",
    "FEATURES_AND_HIGHLIGHTS.md",
    "OFC_QUICKSTART_GUIDE.md",
    "AGENTS.md",
)

TEXT_EXTS = {
    ".md", ".txt", ".py", ".sh", ".fth", ".js", ".json", ".patch",
    ".c", ".cpp", ".h", ".m", ".plist", ".bat", ".css", ".yml", ".yaml", ".html",
}

SANITIZE_REPLACEMENTS: Tuple[Tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"file:///[cC]:/Gemini%20Projects/OFC/"), "./"),
    (re.compile(r"file:///[cC]:/Gemini Projects/OFC/"), "./"),
    (re.compile(r"(?:\./)?assets/screenshots/"), "assets/screenshots/"),
    (re.compile(r"href=\"site/index\.html\""), "href=\"index.html\""),
    (re.compile(r"\(site/index\.html\)"), "(index.html)"),
    (re.compile(r"[cC]:\\Gemini Projects\\OFC\\?"), ""),
    (re.compile(r"[cC]:/Gemini Projects/OFC/?"), ""),
    (re.compile(r"[cC]:\\Users\\[^\s\"'`)]*"), "<HOST_USER_PATH>"),
    (re.compile(r"[cC]:/Users/[^\s\"'`)]*"), "<HOST_USER_PATH>"),
    (re.compile(r"\<AGENT_CACHE>"'`)]*", re.IGNORECASE), "<AGENT_CACHE>"),
    (re.compile(r"<REDACTED_QUAD_SERIAL>"), "<REDACTED_QUAD_SERIAL>"),
    (re.compile(r"<REDACTED_IMAC_SERIAL>"), "<REDACTED_IMAC_SERIAL>"),
    (re.compile(r"<REDACTED_MLB>"), "<REDACTED_MLB>"),
    (re.compile(r"<REDACTED_MLB>"), "<REDACTED_MLB>"),
    (re.compile(r"<REDACTED_MLB>"), "<REDACTED_MLB>"),
    (re.compile(r"00:14:51:(?!aa:bb:cc)[0-9a-fA-F]{2}:[0-9a-fA-F]{2}:([0-9a-fA-F]{2})", re.IGNORECASE), r"00:14:51:XX:XX:\1"),
    (re.compile(r"001451271e([0-9a-fA-F]{2})", re.IGNORECASE), r"001451xxxx\1"),
    (re.compile(r"00145197ed([0-9a-fA-F]{2})", re.IGNORECASE), r"001451xxxx\1"),
    (re.compile(r"\n---\s*\n+##+\s*[^\n]*OFC_TRAIN_CASE[^\n]*\n[\s\S]*?<!-- OFC_TRAIN_CASE:END -->[^\n]*(?:\n+Training cases tagged:[^\n]*)?"), ""),
    (re.compile(r"(?:\s*Training cases tagged:[^\n]*)?"), ""),
    (re.compile(r"<SSH_KEY>"), "<SSH_KEY>"),
    (re.compile(r"https?://gitlab\.com/epicycle-labs-group/[A-Za-z0-9._-]+(?:\.git)?"), "<PRIVATE_ARCHIVE_REPO>"),
    (re.compile(r"gitlab\.com/epicycle-labs-group/[A-Za-z0-9._-]+(?:\.git)?"), "<PRIVATE_ARCHIVE_REPO>"),
    (re.compile(r"epicycle-labs-group/[A-Za-z0-9._-]+"), "<PRIVATE_ARCHIVE_REPO>"),
    (re.compile(r"\b(?:<THIRD_PARTY_GAME>(?:\.app)?|<THIRD_PARTY_GAME>|<THIRD_PARTY_GAME>)\b", re.IGNORECASE), "<THIRD_PARTY_GAME>"),
)

# Emails explicitly permitted in public export (designated DMCA contact).
ALLOWED_EMAILS = ("dmca@epicyclelabs.com",)

HARD_DENY_PATTERNS: Tuple[Tuple[str, re.Pattern[str]], ...] = (
    ("gemini_path", re.compile(r"\<AGENT_CACHE>", re.IGNORECASE)),
    ("ssh_key_name", re.compile(r"<SSH_KEY>", re.IGNORECASE)),
    ("gitlab_pat", re.compile(r"glpat-[A-Za-z0-9_\-]{8,}")),
    ("github_pat", re.compile(r"(ghp_[A-Za-z0-9]{10,}|github_pat_[A-Za-z0-9_]{10,})")),
    ("private_key_pem", re.compile(r"BEGIN (?:RSA|OPENSSH|EC|DSA) PRIVATE KEY")),
    ("personal_email", re.compile(r"[A-Za-z0-9._%+-]+@(?:gmail|yahoo|hotmail|icloud|outlook)\.com|jeff\.dauber@epicyclelabs\.com", re.IGNORECASE)),
    ("private_gitlab_url", re.compile(r"(?:gitlab\.com/)?epicycle-labs-group/", re.IGNORECASE)),
    ("uplink_onlink", re.compile(r"\b(?:<THIRD_PARTY_GAME>|<THIRD_PARTY_GAME>|<THIRD_PARTY_GAME>)\b", re.IGNORECASE)),
    ("quad_serial", re.compile(r"<REDACTED_QUAD_SERIAL>")),
    ("imac_serial", re.compile(r"<REDACTED_IMAC_SERIAL>")),
    ("mlb_serial", re.compile(r"(<REDACTED_MLB>|<REDACTED_MLB>|<REDACTED_MLB>)")),
    ("win_user_path", re.compile(r"[cC]:\\Users\\")),
)


def collect_allowlist(repo_root: Path = REPO_ROOT) -> List[Tuple[Path, str]]:
    """Return deterministic list of (src_path, export_rel_path)."""
    items: List[Tuple[Path, str]] = []

    def add_file(rel: str, dst: str | None = None) -> None:
        p = repo_root / rel
        if p.is_file():
            items.append((p, dst if dst is not None else rel))

    def add_glob(folder_rel: str, pattern: str, dst_prefix: str, exclude_substr: Tuple[str, ...] = ()) -> None:
        d = repo_root / folder_rel
        if not d.is_dir():
            return
        for p in sorted(d.glob(pattern)):
            if not p.is_file():
                continue
            if any(ex in p.name for ex in exclude_substr):
                continue
            items.append((p, f"{dst_prefix}/{p.name}"))

    # Root legal/entry docs, all top-level .md manuals, landing page, screenshots & verbatim LICENSES/
    add_file("LICENSE", "LICENSE")
    add_file("Launch_OFC_Mission_Control.bat", "Launch_OFC_Mission_Control.bat")
    for p in sorted(repo_root.glob("*.md")):
        if p.is_file():
            items.append((p, p.name))
    add_file("site/index.html", "index.html")
    add_glob("captures/release_screenshots", "*.png", "assets/screenshots")
    add_file("assets/ofc_desktop_wallpaper_v1.jpg", "assets/ofc_desktop_wallpaper_v1.jpg")
    add_file("live_session/ofc_icon.ico", "assets/ofc_icon.ico")
    add_glob("LICENSES", "*.txt", "LICENSES")

    # ofc-bios/
    add_glob("captures/ofc_bios_v2_build", "*.fth", "ofc-bios", exclude_substr=(".bak",))
    add_file("captures/nvme_and_nvram_mini_build/nvme_disk.fth", "ofc-bios/nvme_disk.fth")
    for fn in (
        "build_ofc_bios_v2_shell.py",
        "audit_ofc_bios_v2_suite.py",
        "audit_forth_stack_balance.py",
        "stage_and_verify_ofc_bios_v2.py",
    ):
        add_file(f"live_session/{fn}", f"ofc-bios/{fn}")
    add_file("tools/ofc_bios_nvram_helper.py", "ofc-bios/ofc_bios_nvram_helper.py")
    add_file("tools/test_ofc_bios_installer.py", "ofc-bios/test_ofc_bios_installer.py")
    for fn in ("OFCBiosInstaller.m", "build_wsl.sh"):
        add_file(f"tools/ofc_bios_installer/{fn}", f"ofc-bios/installer_app/{fn}")

    # mission-control/
    for fn in (
        "ofc_supervisor.py",
        "live_of_window.py",
        "ofc_link.py",
        "ofc_headless_netboot.py",
        "ofc_targets.py",
        "ofc_chiptune_synth.py",
    ):
        add_file(f"live_session/{fn}", f"mission-control/{fn}")
    add_file("tools/ofc_safe_reboot.py", "mission-control/ofc_safe_reboot.py")

    # build-system/wsl-cross/
    for fn in (
        "01_setup_wsl_prereqs.sh",
        "02_pull_target_sysroot.sh",
        "03_build_cctools_and_gcc.sh",
        "ld64_253_9_ppc_branch_island.patch",
        "mozconfig-ofc-net-wsl-cross",
        "README.md",
    ):
        add_file(f"tools/cross_ppc_wsl/{fn}", f"build-system/wsl-cross/{fn}")
    add_file("live_session/setup_ofc_osxcross.sh", "build-system/wsl-cross/setup_ofc_osxcross.sh")
    for rel, dst_name in (
        ("tools/ofc_companion/build_wsl.sh", "companion_build_wsl.sh"),
        ("tools/ofc_vidplay/build_wsl.sh", "vidplay_build_wsl.sh"),
        ("tools/ofc_cybergrid_saver/build_wsl.sh", "cybergrid_saver_build_wsl.sh"),
        ("tools/ppc_sysfix/build_wsl.sh", "ppc_sysfix_build_wsl.sh"),
        ("tools/build_ofc_optical_loopback_wsl.sh", "optical_loopback_build_wsl.sh"),
        ("tools/ofc_bios_installer/build_wsl.sh", "bios_installer_build_wsl.sh"),
        ("tools/icloud_ppc/build_wsl.sh", "icloud_ppc_build_wsl.sh"),
        ("tools/appstore_ppc/build_wsl.sh", "appstore_ppc_build_wsl.sh"),
        ("tools/internet_accounts_ppc/build_wsl.sh", "internet_accounts_ppc_build_wsl.sh"),
    ):
        add_file(rel, f"build-system/wsl-cross/recipes/{dst_name}")

    # build-system/target-ppc/
    for fn in ("README_TARGET_PPC_TOOLCHAIN.md", "verify_target_toolchain.sh"):
        add_file(f"tools/target_ppc_devtools/{fn}", f"build-system/target-ppc/{fn}")
    for fn in ("stage_ppc_devtools_and_kext_sdk.py", "stage_macports_ppc_binary_pkgs.py"):
        add_file(f"live_session/{fn}", f"build-system/target-ppc/{fn}")
    pack_root = repo_root / "sdk" / "ppc_native_pack"
    if pack_root.is_dir():
        for p in sorted(pack_root.rglob("*")):
            if p.is_file() and (p.suffix.lower() in (".c", ".cpp", ".h", ".plist", ".sh") or p.name == "Makefile"):
                rel_pack = p.relative_to(pack_root).as_posix()
                items.append((p, f"build-system/target-ppc/ppc_native_pack/{rel_pack}"))

    # devtools/host/
    for fn in (
        "of_romtool.py",
        "of_fcode_tool.py",
        "of_full_symbolicator.py",
        "of_quad_527f1_analyzer.py",
        "of_smu_m16c_analyzer.py",
        "of_smu_ronh_forth_decompiler.py",
        "of_satn_m16c_analyzer.py",
        "of_osx_bootx_and_xnu_analyzer.py",
        "of_bootrom_unpacker.py",
        "of_unpack_bootrom_parcels.py",
        "of_dumpster_decompiler.py",
        "of_decompile_subsystems.py",
        "of_offline_sleuth.py",
        "recover_reroute64_symbols.py",
    ):
        add_file(f"live_session/{fn}", f"devtools/host/{fn}")

    # devtools/target/
    add_file("live_session/ofc_ppc_cross_os_bench.py", "devtools/target/ofc_ppc_cross_os_bench.py")
    add_file("live_session/ofc_quad_lcs_health_suite.py", "devtools/target/ofc_quad_lcs_health_suite.py")
    for fn in ("audit_gpu_kexts_10_8_5.py", "test_apple_native_services.py", "ofc_osx_platform_audit.py"):
        add_file(f"tools/{fn}", f"devtools/target/{fn}")

    # debug-suite/host/
    for fn in (
        "ofc_kdp_debugger.py",
        "ofc_mach_debugger.py",
        "ofc_deep_dependency_debugger.py",
        "run_mach_histogram.py",
        "ofc_coredump_browser.py",
        "g5_quad_of_flight_recorder.py",
    ):
        add_file(f"live_session/{fn}", f"debug-suite/host/{fn}")
    add_file("tools/capture_ofc_vram_screens.py", "debug-suite/host/capture_ofc_vram_screens.py")

    # debug-suite/target/
    for fn in (
        "ofc_fast_mach_hist.py",
        "ofc_optical_loopback.c",
        "test_ofc_optical_loopback.py",
        "ofc_pump_b_sweep.py",
        "ofc_coreaudio_health.py",
    ):
        add_file(f"tools/{fn}", f"debug-suite/target/{fn}")

    # sdk/
    for fn in ("mission_control_modules.json", "targets.example.json", "ofc_release_manifest.json", "community_endpoints.json"):
        add_file(f"config/{fn}", f"sdk/{fn}")
    add_file("sdk/OFC_AI_AGENT_SDK_REFERENCE.md", "sdk/OFC_AI_AGENT_SDK_REFERENCE.md")
    add_glob("tools/agent_lib", "*.py", "sdk/agent_lib")
    add_file("tools/agent_lib/README.md", "sdk/agent_lib/README.md")

    # ofc-net/
    add_glob("patches/ofc_net", "*.patch", "ofc-net/patches")
    add_glob("patches/ofc_net", "*.js", "ofc-net/patches")
    add_file("patches/ofc_net/ublock0_youtube_video_first_filters.txt", "ofc-net/patches/ublock0_youtube_video_first_filters.txt")
    for fn in ("ofc_vidplay.m", "ofc_yt_bridge.py", "org.ofc.ytbridge.plist"):
        add_file(f"tools/ofc_vidplay/{fn}", f"ofc-net/vidplay/{fn}")
    add_file("tools/apple_media_ppc/vda_ppc.c", "ofc-net/vda/vda_ppc.c")
    add_file("tools/ofc_browser_standard_bench.py", "ofc-net/ofc_browser_standard_bench.py")
    add_file("tools/ofc_net_regression_bench.py", "ofc-net/ofc_net_regression_bench.py")

    # osx-10.8.5-ofc/ (source files ONLY -- zero .dylib binaries!)
    for fn in (
        "ofc_memgovernor.py",
        "com.ofc.memgovernor.plist",
        "ofc_card_affinity_balancer.py",
        "com.ofc.cardaffinity.plist",
        "ofc_10_8_5_housekeeping.sh",
        "ofc_aftermarket_cooling_override.sh",
        "ofc_osx_system_accelerator.py",
        "ofc_osx_sharing_fix.py",
        "ofc_icloud_pref_fix.py",
        "com.ofc.icloudpref.plist",
        "ofc_appstore_fix.py",
        "ofc_keychain_certs.py",
        "ofc_internet_accounts_fix.py",
        "org.ofc.companion.plist",
    ):
        add_file(f"tools/{fn}", f"osx-10.8.5-ofc/{fn}")
    add_file("tools/ofc_companion/OFCCompanion.m", "osx-10.8.5-ofc/OFCCompanion.m")
    for rel in (
        "tools/icloud_ppc/ofc_aos_nac_shim.m",
        "tools/icloud_ppc/ofc_aos_nac_x64.c",
        "tools/appstore_ppc/ofc_commerce_mdfix.c",
        "tools/osx_sharing_ppc/ofc_writeconfigd.m",
        "tools/osx_sharing_ppc/ab_lockfile_shim.m",
        "tools/osx_sharing_ppc/com.apple.systempreferences.writeconfig.plist",
        "tools/internet_accounts_ppc/ofc_iaplugins.m",
        "tools/internet_accounts_ppc/ia_stub.m",
        "tools/ppc_sysfix/ofc_ppc_sysfix.c",
    ):
        add_file(rel, f"osx-10.8.5-ofc/shims/{Path(rel).name}")
    for fn in ("ofc_thermal_guard.py", "ofc_imac_g5_profile_tune.py"):
        add_file(f"captures/ml_ppc_ofc1_build/{fn}", f"osx-10.8.5-ofc/{fn}")

    # installer/ (public source tooling; DMG packager kept in private repo because it embeds DMG-only legal notices & game-gate checks)
    for fn in (
        "ofc_ml_10_8_5_ofc1_provisioner.py",
        "ofc_universal_gpu_pkg.py",
        "ofc_xnu_slppc_dualboot_builder.py",
    ):
        add_file(f"live_session/{fn}", f"installer/{fn}")
    add_file("tools/export_public_github.py", "installer/export_public_github.py")

    # docs/ (markdown architecture whitepapers only; exclude commercial-game/internal LLM/eval/draft dossiers)
    excluded_docs = (
        "161_OFC_10_8_5_Community_Release_Master_Plan.md",
        "162_Onlink_",
        "165_MC_Package_Hosting_",
        "166_GitHub_",
        "167_Onlink_",
        "168_Onlink_",
        "183_Local_Qwen_",
        "188_OFC_v2_Open_Decisions_",
        "194_RC1_Final_Execution_Plan_",
        "MACINTOSH_GARDEN_RELEASE_POST",
        "PATREON_CREATOR_SETUP_KIT",
        "FORUM_RELEASE_POSTS_",
    )
    excluded_quad_docs = (
        "81_WP6_",
        "91_WP6_",
        "100_Software_Stack_Backfill_",
        "101_Hardware_Bringup_Backfill_",
        "102_PPC970_Backfill_",
        "103_SMU_SATN_Backfill_",
        "104_Local_LLM_Eval_",
        "105_Complete_200Case_",
        "121_LocalLLM_Eval_",
        "155_OFC_Net_Wave13_14_Bugs_and_Perf_Cases.md",
        "156_OFC_BIOS_v22_Forth_and_SATN_Cases.md",
        "157_OFC_Abstention_and_Safety_Cases.md",
        "158_OFC_JSON_Triage_",
        "158_Strict_JSON_",
        "159_OFC_Py25_Py3_",
        "159_OnPolicy_Qwen9B_",
        "160_OFC_Medium_Context_",
        "161_OnPolicy_Qwen9B_",
        "162_Wine_winemac_",
        "163_OFC_Hybrid_Grid_",
        "164_OFC_Hybrid_Grid_",
        "168_OFC_Diagnostic_Benchmark_",
        "169_EvalClean119_",
        "170_EvalClean119_",
        "171_EvalClean119_",
        "172_EvalClean119_",
        "173_EvalClean119_",
    )
    add_glob("docs", "*.md", "docs", exclude_substr=excluded_docs)
    add_glob("decompiled_rom/quad_5_2_7f1", "*.md", "docs/quad_5_2_7f1", exclude_substr=excluded_quad_docs)

    return items


def sanitize_text(text: str) -> str:
    out = text
    for pat, repl in SANITIZE_REPLACEMENTS:
        out = pat.sub(repl, out)
    return out


def _is_forbidden_binary(path: Path) -> bool:
    name = path.name.lower()
    if name.endswith(".tar.gz"):
        return True
    return path.suffix.lower() in FORBIDDEN_EXTS


_MD_LINK_RE = re.compile(r"(!?)\[([^\]]*)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
_HTML_LINK_RE = re.compile(r'(?:href|src)="([^"#]+)(?:#[^"]*)?"')
_FENCE_SPLIT_RE = re.compile(r"(```[\s\S]*?```)")
_EXTERNAL_SCHEMES = ("http://", "https://", "mailto:", "data:", "javascript:", "sidecar://", "conversation://")
_DIR_MAP: Tuple[Tuple[str, str], ...] = (
    ("decompiled_rom/quad_5_2_7f1", "docs/quad_5_2_7f1"),
    ("tools/cross_ppc_wsl", "build-system/wsl-cross"),
    ("captures/ofc_bios_v2_build", "ofc-bios"),
    ("captures/release_screenshots", "assets/screenshots"),
    ("tools/agent_lib", "sdk/agent_lib"),
    ("patches/ofc_net", "ofc-net/patches"),
    ("tools/ofc_vidplay", "ofc-net/vidplay"),
)
_GITATTRIBUTES_CONTENT = "* text=auto eol=lf\n*.png binary\n*.jpg binary\n*.ico binary\n"


def _norm_posix(path_str: str) -> str:
    s = path_str.replace("\\", "/")
    while s.startswith("./"):
        s = s[2:]
    return s.rstrip("/")


def _read_win_cred_secrets() -> List[Tuple[str, str]]:
    """Read known PAT targets from Windows Credential Manager (never printed)."""
    if sys.platform != "win32":
        return []

    class _FILETIME(ctypes.Structure):
        _fields_ = [("dwLowDateTime", wintypes.DWORD), ("dwHighDateTime", wintypes.DWORD)]

    class _CREDENTIALW(ctypes.Structure):
        _fields_ = [
            ("Flags", wintypes.DWORD),
            ("Type", wintypes.DWORD),
            ("TargetName", wintypes.LPWSTR),
            ("Comment", wintypes.LPWSTR),
            ("LastWritten", _FILETIME),
            ("CredentialBlobSize", wintypes.DWORD),
            ("CredentialBlob", ctypes.POINTER(ctypes.c_ubyte)),
            ("Persist", wintypes.DWORD),
            ("AttributeCount", wintypes.DWORD),
            ("Attributes", ctypes.c_void_p),
            ("TargetAlias", wintypes.LPWSTR),
            ("UserName", wintypes.LPWSTR),
        ]

    advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
    advapi32.CredReadW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(ctypes.POINTER(_CREDENTIALW))]
    advapi32.CredReadW.restype = wintypes.BOOL
    advapi32.CredFree.argtypes = [ctypes.c_void_p]
    found: List[Tuple[str, str]] = []
    for target in ("OFC_PATREON_ACCESS_TOKEN", "OFC_GITHUB_PAT", "OFC_GITLAB_PAT"):
        pcred = ctypes.POINTER(_CREDENTIALW)()
        if not advapi32.CredReadW(target, 1, 0, ctypes.byref(pcred)):
            continue
        try:
            raw = bytes(ctypes.string_at(pcred.contents.CredentialBlob, pcred.contents.CredentialBlobSize))
            if len(raw) % 2 == 0 and b"\x00" in raw:
                val = raw.decode("utf-16-le", errors="ignore").rstrip("\x00").strip()
            else:
                val = raw.decode("utf-8", errors="ignore").rstrip("\x00").strip()
            if len(val) >= 12:
                found.append((target, val))
        finally:
            advapi32.CredFree(pcred)
    return found


def rewrite_markdown_links(export_dir: Path, items: List[Tuple[Path, str]], repo_root: Path) -> None:
    """Rewrite relative Markdown links to exported layout; unwrap non-exported targets cleanly."""
    from urllib.parse import unquote

    src_to_dst: Dict[str, str] = {}
    dst_to_src: Dict[str, Path] = {}
    base_counts: Dict[str, List[str]] = {}
    export_resolved = export_dir.resolve()

    for src, rel in items:
        src_rel = src.resolve().relative_to(repo_root.resolve()).as_posix()
        src_to_dst[src_rel] = rel
        dst_to_src[rel] = src
        bn = Path(rel).name
        base_counts.setdefault(bn, []).append(rel)

    unique_base: Dict[str, str] = {k: v[0] for k, v in base_counts.items() if len(v) == 1}

    def _resolve_exported(md_dst_rel: str, raw_target: str) -> str | None:
        tgt_unq = unquote(raw_target)
        # 1. Exact src_to_dst relative to repo_root
        norm = _norm_posix(tgt_unq)
        if norm in src_to_dst:
            return src_to_dst[norm]
        # 2. Relative to original source file's parent in repo_root
        orig_src = dst_to_src.get(md_dst_rel)
        if orig_src is not None:
            try:
                cand_src = (orig_src.parent / tgt_unq).resolve()
                cand_src_rel = cand_src.relative_to(repo_root.resolve()).as_posix()
                if cand_src_rel in src_to_dst:
                    return src_to_dst[cand_src_rel]
                # Directory target check
                for src_d, dst_d in _DIR_MAP:
                    if cand_src_rel == src_d or norm == src_d:
                        if (export_dir / dst_d).exists():
                            return dst_d
                    if cand_src_rel.startswith(src_d + "/"):
                        mapped = dst_d + cand_src_rel[len(src_d):]
                        if (export_dir / mapped).exists():
                            return mapped
            except (ValueError, OSError):
                pass
        # 3. Direct dir map on normalized path
        for src_d, dst_d in _DIR_MAP:
            if norm == src_d and (export_dir / dst_d).exists():
                return dst_d
            if norm.startswith(src_d + "/"):
                mapped = dst_d + norm[len(src_d):]
                if (export_dir / mapped).exists():
                    return mapped
        # 4. Unique basename fallback (only for code/doc files, not excluded binaries)
        bn = Path(norm).name
        if bn and bn in unique_base and not norm.startswith("Reference Material Archive"):
            cand_dst = unique_base[bn]
            if Path(cand_dst).suffix.lower() not in FORBIDDEN_EXTS:
                return cand_dst
        return None

    for rel, _orig in list(dst_to_src.items()):
        md_path = export_dir / rel
        if md_path.suffix.lower() != ".md" or not md_path.is_file():
            continue
        txt = md_path.read_text(encoding="utf-8", errors="replace")
        parts = _FENCE_SPLIT_RE.split(txt)
        changed = False
        for i in range(0, len(parts), 2):
            seg = parts[i]

            def _repl(m: re.Match[str]) -> str:
                nonlocal changed
                bang, label, url = m.group(1), m.group(2), m.group(3)
                if url.startswith(_EXTERNAL_SCHEMES) or url.startswith("#"):
                    return m.group(0)
                if "#" in url:
                    url_path, frag = url.split("#", 1)
                    frag_sfx = "#" + frag
                else:
                    url_path, frag_sfx = url, ""
                if not url_path:
                    return m.group(0)
                # Keep if already valid inside export_dir
                try:
                    cand_cur = (md_path.parent / unquote(url_path)).resolve()
                    cand_cur.relative_to(export_resolved)
                    if cand_cur.exists():
                        return m.group(0)
                except (ValueError, OSError):
                    pass
                mapped_dst = _resolve_exported(rel, url_path)
                if mapped_dst is not None:
                    rel_new = os.path.relpath(export_dir / mapped_dst, md_path.parent).replace("\\", "/")
                    changed = True
                    return f"{bang}[{label}]({rel_new}{frag_sfx})"
                # Target was excluded/not exported: unwrap cleanly so zero 404s remain
                changed = True
                if bang == "!":
                    return f"`{label}` *(capture not redistributed)*"
                if "`" in label or "**" in label:
                    return label
                return f"`{label}`"

            new_seg = _MD_LINK_RE.sub(_repl, seg)
            parts[i] = new_seg
        if changed:
            md_path.write_text("".join(parts), encoding="utf-8", newline="\n")


def _check_broken_links(export_dir: Path, p: Path, rel: str, txt: str) -> List[str]:
    from urllib.parse import unquote

    out: List[str] = []
    export_resolved = export_dir.resolve()
    ext = p.suffix.lower()
    if ext == ".md":
        txt_nc = _FENCE_SPLIT_RE.sub("", txt)
        targets = [m.group(3).split("#", 1)[0] for m in _MD_LINK_RE.finditer(txt_nc)]
        targets += [m.group(1) for m in _HTML_LINK_RE.finditer(txt_nc)]
    elif ext == ".html":
        targets = [m.group(1) for m in _HTML_LINK_RE.finditer(txt)]
    else:
        return out
    for t in targets:
        if not t or t.startswith(_EXTERNAL_SCHEMES) or t.startswith("#"):
            continue
        try:
            cand = (p.parent / unquote(t)).resolve()
            cand.relative_to(export_resolved)
            ok = cand.exists()
        except (ValueError, OSError):
            ok = False
        if not ok:
            out.append(f"BROKEN_LINK: {rel} -> {t}")
    return out


def verify_export_tree(export_dir: Path) -> List[str]:
    """Verify exported tree against copyright, secret, size, legal, and broken-link gates."""
    violations: List[str] = []
    live_creds = _read_win_cred_secrets()
    for req in REQUIRED_LEGAL:
        rp = export_dir / req
        if not rp.is_file() or rp.stat().st_size == 0:
            violations.append(f"MISSING_LEGAL: {req}")

    for p in sorted(export_dir.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(export_dir).as_posix()
        if rel in ("SHA256SUMS.txt", ".gitattributes", ".nojekyll"):
            continue
        if _is_forbidden_binary(p):
            violations.append(f"FORBIDDEN_BINARY: {rel}")
            continue
        sz = p.stat().st_size
        if sz > MAX_FILE_BYTES:
            violations.append(f"OVERSIZE: {rel} ({sz} B > {MAX_FILE_BYTES})")
        if p.suffix.lower() in TEXT_EXTS or p.name in ("LICENSE",):
            try:
                txt = p.read_text(encoding="utf-8", errors="replace")
            except OSError as exc:
                violations.append(f"READ_ERROR: {rel}: {exc}")
                continue
            for cred_name, cred_val in live_creds:
                if cred_val in txt:
                    violations.append(f"SECRET_CRED({cred_name}): {rel}")
            for label, pat in HARD_DENY_PATTERNS:
                if rel == "installer/export_public_github.py":
                    # The exporter source itself defines the regex deny-list literals.
                    continue
                if label == "personal_email":
                    bad_emails = [
                        m.group(0)
                        for m in pat.finditer(txt)
                        if m.group(0).lower() not in ALLOWED_EMAILS
                    ]
                    if bad_emails:
                        violations.append(f"SECRET_OR_PII({label}): {rel} ({bad_emails[0]})")
                    continue
                if pat.search(txt):
                    violations.append(f"SECRET_OR_PII({label}): {rel}")
            if p.suffix.lower() in (".md", ".html"):
                violations.extend(_check_broken_links(export_dir, p, rel, txt))
    return violations


def write_sha256sums(export_dir: Path) -> Path:
    lines: List[str] = []
    for p in sorted(export_dir.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(export_dir).as_posix()
        if rel == "SHA256SUMS.txt":
            continue
        h = hashlib.sha256(p.read_bytes()).hexdigest()
        lines.append(f"{h}  {rel}")
    out_p = export_dir / "SHA256SUMS.txt"
    out_p.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return out_p


def run_export(export_dir: Path, repo_root: Path = REPO_ROOT, dry_run: bool = True) -> Dict[str, object]:
    items = collect_allowlist(repo_root)
    export_dir.mkdir(parents=True, exist_ok=True)
    total_bytes = 0
    for src, rel in items:
        dst = export_dir / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        if src.suffix.lower() in TEXT_EXTS or src.name == "LICENSE":
            raw = src.read_text(encoding="utf-8", errors="replace")
            clean = sanitize_text(raw)
            dst.write_text(clean, encoding="utf-8", newline="\n")
        else:
            shutil.copyfile(src, dst)
        total_bytes += dst.stat().st_size

    # Also write docs/index.html so GitHub Pages works cleanly from either / or /docs
    landing_src = repo_root / "site" / "index.html"
    if landing_src.is_file():
        raw_html = sanitize_text(landing_src.read_text(encoding="utf-8", errors="replace"))
        docs_html = raw_html.replace('href="./', 'href="../').replace('src="./', 'src="../')
        docs_html = docs_html.replace('"./assets/screenshots/"', '"../assets/screenshots/"')
        docs_idx = export_dir / "docs" / "index.html"
        docs_idx.parent.mkdir(parents=True, exist_ok=True)
        docs_idx.write_text(docs_html, encoding="utf-8", newline="\n")
        total_bytes += docs_idx.stat().st_size

    # Rewrite moved Markdown relative links & unwrap non-exported binary links
    rewrite_markdown_links(export_dir, items, repo_root)

    # Emit LF-enforced .gitattributes and .nojekyll BEFORE hashing so SHA256SUMS.txt matches on Windows clones
    ga_path = export_dir / ".gitattributes"
    ga_path.write_text(_GITATTRIBUTES_CONTENT, encoding="utf-8", newline="\n")
    total_bytes += ga_path.stat().st_size

    nj_path = export_dir / ".nojekyll"
    nj_path.write_text("", encoding="utf-8", newline="\n")

    write_sha256sums(export_dir)
    violations = verify_export_tree(export_dir)
    return {
        "version": VERSION,
        "dry_run": dry_run,
        "file_count": len(items),
        "total_bytes": total_bytes,
        "violations": violations,
        "ok": len(violations) == 0,
    }


def main(argv: List[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Allowlist-only sanitized public GitHub exporter (no push).")
    ap.add_argument("--export-dir", type=Path, default=None, help="Output directory for clean orphan export")
    ap.add_argument("--dry-run", action="store_true", help="Stage to a temp directory, audit, and remove")
    ap.add_argument("--json", action="store_true", help="Emit JSON summary")
    args = ap.parse_args(argv)

    if args.dry_run or args.export_dir is None:
        with tempfile.TemporaryDirectory(prefix="ofc_public_export_") as td:
            res = run_export(Path(td), dry_run=True)
    else:
        res = run_export(args.export_dir, dry_run=False)

    if args.json:
        print(json.dumps(res, indent=2))
    else:
        print(
            f"EXPORT v{res['version']} dry_run={res['dry_run']} "
            f"files={res['file_count']} bytes={res['total_bytes']:,} "
            f"violations={len(res['violations'])} ok={res['ok']}"
        )
        for v in res["violations"][:40]:
            print(f"  VIOLATION: {v}")
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
