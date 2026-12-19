#!/usr/bin/env python3
"""Mechanical compatibility patches for Yocto/OE *master* (garburn) layers.

BitBake master requires boolean task flags/variables to be the strings
"True"/"False"; many upstream recipes on master still use "1"/"0". This
script rewrites those assignments (and a few bb.utils.contains() calls that
compare against a now-boolean variable) in the cloned upstream layers.

Run once after cloning the layers (setup-build.sh does this automatically).
"""

import os
import re

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "sources")
LAYERS = [
    "openembedded-core",
    "meta-openembedded",
    "meta-raspberrypi",
    "meta-yocto",
]

BOOL_VARS = [
    "INHIBIT_DEFAULT_DEPS", "CLEANBROKEN", "ALLOW_EMPTY", "EXCLUDE_FROM_WORLD",
    "UPSTREAM_VERSION_UNKNOWN", "UPSTREAM_CHECK_COMMITS", "PTEST_EXPECT_FAILURE",
    "INHIBIT_PACKAGE_DEBUG_SPLIT", "INHIBIT_PACKAGE_STRIP", "INHIBIT_AUTOTOOLS_DEPS",
    "INHIBIT_UPDATERCD_BBCLASS", "INHIBIT_SYSROOT_STRIP", "CCACHE_DISABLE",
    "PACKAGEGROUP_DISABLE_COMPLEMENTARY", "NOAUTOPACKAGEDEBUG", "CGO_ENABLED",
    "PTEST_ENABLED", "DEBIAN_NOAUTONAME", "REMOVE_LIBTOOL_LA", "SPDX_DEPLOY_SBOM",
    "KERNEL_VERSION_SANITY_SKIP", "LOCALE_UTF8_IS_DEFAULT",
    "LOCALE_GENERATION_WITH_CROSS-LOCALEDEF",
]

VAR_PAT = re.compile(
    r"^(" + "|".join(BOOL_VARS) + r")((?::[A-Za-z0-9_.$%{}-]+)*)\s*=\s*\"([01])\"",
    re.M,
)
FLAG_PAT = re.compile(r"(\[(?:noexec|network|nostamp|export|progress)\] = )\"([01])\"")
CONTAINS_PAT = re.compile(
    r"bb\.utils\.contains\(\s*'([A-Z0-9_:]+)'\s*,\s*'True'\s*,\s*"
    r"('[^']*'|\"[^\"]*\")\s*,\s*('[^']*'|\"[^\"]*\")\s*,\s*d\s*\)"
)


def rewrite(path):
    with open(path, encoding="utf-8", errors="ignore") as fh:
        src = fh.read()
    out = VAR_PAT.sub(
        lambda m: f'{m.group(1)}{m.group(2)} = "{"True" if m.group(3) == "1" else "False"}"',
        src,
    )
    out = FLAG_PAT.sub(
        lambda m: f'{m.group(1)}"{"True" if m.group(2) == "1" else "False"}"', out
    )
    out = CONTAINS_PAT.sub(
        lambda m: f"({m.group(2)} if d.getBool('{m.group(1)}') else {m.group(3)})", out
    )
    # One recipe returns "1" from an inline Python expression.
    out = out.replace(
        'EXCLUDE_FROM_WORLD = "${@\'0\' if d.getVar(\'PREFERRED_PROVIDER_coreutils\') == \'uutils-coreutils\' else \'1\'}"',
        'EXCLUDE_FROM_WORLD = "${@\'False\' if d.getVar(\'PREFERRED_PROVIDER_coreutils\') == \'uutils-coreutils\' else \'True\'}"',
    )
    # libc-package compares this variable against the literal "1"; our patch
    # above changes it to "True", so accept both spellings.
    out = out.replace('if use_cross_localedef == "1" :',
                      'if use_cross_localedef in ("1", "True") :')
    out = out.replace('if use_cross_localedef == "1":',
                      'if use_cross_localedef in ("1", "True"):')
    # BitBake master stores "True" assignments as Python bools, so getVar()
    # returns True (not "True") and the string comparison above still
    # misses. Accept the bool as well; otherwise libc-package always
    # falls back to the qemu localedef path.
    out = out.replace('if use_cross_localedef in ("1", "True") :',
                      'if use_cross_localedef in ("1", "True", True) :')
    out = out.replace('if use_cross_localedef in ("1", "True"):',
                      'if use_cross_localedef in ("1", "True", True):')
    if out != src:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(out)
        return True
    return False


def fix_broken_symlinks():
    """SMB workspaces check out git symlinks as plain text files.

    OE-core's cross-intercept/ar is a symlink to native-intercept/ar; when it
    becomes a text file, running it fails with 'no such file or directory'.
    Replace it with a real copy of the target script.
    """
    base = os.path.join(ROOT, "openembedded-core", "scripts")
    link = os.path.join(base, "cross-intercept", "ar")
    target = os.path.join(base, "native-intercept", "ar")
    if os.path.isfile(target) and os.path.isfile(link):
        with open(link, encoding="utf-8", errors="ignore") as fh:
            if fh.read().strip().endswith("native-intercept/ar"):
                with open(target, encoding="utf-8") as src:
                    content = src.read()
                with open(link, "w", encoding="utf-8") as dst:
                    dst.write(content)
                os.chmod(link, 0o755)
                return 1
    return 0


def fix_udev_hwdb_intercept():
    """Guard the hwdb.bin chown in the update_udev_hwdb intercept.

    Images without hwdb files make udevadm print "No hwdb files found,
    skipping." and create no hwdb.bin; the unconditional chown then
    fails and aborts do_rootfs.
    """
    path = os.path.join(ROOT, "openembedded-core", "scripts",
                        "postinst-intercepts", "update_udev_hwdb")
    if not os.path.isfile(path):
        return 0
    with open(path, encoding="utf-8", errors="ignore") as fh:
        src = fh.read()
    old = "\t\tchown root:root $D${UDEVLIBDIR}/udev/hwdb.bin\n"
    new = ("\t\tif [ -e $D${UDEVLIBDIR}/udev/hwdb.bin ]; then\n"
           "\t\t\tchown root:root $D${UDEVLIBDIR}/udev/hwdb.bin\n"
           "\t\tfi\n")
    if old in src and "if [ -e $D${UDEVLIBDIR}/udev/hwdb.bin ]" not in src:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(src.replace(old, new))
        return 1
    return 0


def fix_update_mandb_intercept():
    """Skip the update_mandb intercept when man-db is not in the image.

    Minimal images have no /etc/man_db.conf; the sed on it then fails
    under `set -e` and aborts do_rootfs.
    """
    path = os.path.join(ROOT, "openembedded-core", "scripts",
                        "postinst-intercepts", "update_mandb")
    if not os.path.isfile(path):
        return 0
    with open(path, encoding="utf-8", errors="ignore") as fh:
        src = fh.read()
    old = "set -eu\n"
    new = ("set -eu\n\n"
           "# No man-db in minimal images: nothing to update.\n"
           "[ -e $D${sysconfdir}/man_db.conf ] || exit 0\n")
    if old in src and "man_db.conf ] || exit 0" not in src:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(src.replace(old, new, 1))
        return 1
    return 0


def fix_intercept_guards():
    """Skip postinst intercepts whose component is absent from the image.

    Minimal headless images have no desktop/mime/font/gtk/gio/pixbuf
    infrastructure; several intercept scripts then fail (command not
    found / missing binary under qemu wrapper) and abort do_rootfs.
    Each guard is a no-op when the component is present.
    """
    guards = {
        "update_desktop_database": (
            "update-desktop-database $D${desktop_dir}",
            "command -v update-desktop-database >/dev/null 2>&1 || exit 0\n"
            "[ -d $D${desktop_dir} ] || exit 0\n\n"
            "update-desktop-database $D${desktop_dir}"),
        "update_font_cache": (
            "rm -f $D${fontconfigcachedir}/CACHEDIR.TAG",
            "[ -x $D${libexecdir}/${binprefix}fc-cache ] || exit 0\n\n"
            "rm -f $D${fontconfigcachedir}/CACHEDIR.TAG"),
        "update_gio_module_cache": (
            "PSEUDO_UNLOAD=1 ${binprefix}qemuwrapper -L $D "
            "$D${libexecdir}/${binprefix}gio-querymodules",
            "[ -x $D${libexecdir}/${binprefix}gio-querymodules ] || exit 0\n\n"
            "PSEUDO_UNLOAD=1 ${binprefix}qemuwrapper -L $D "
            "$D${libexecdir}/${binprefix}gio-querymodules"),
        "update_pixbuf_cache": (
            "export GDK_PIXBUF_MODULEDIR=",
            "[ -x $D${libdir}/gdk-pixbuf-2.0/gdk-pixbuf-query-loaders ] "
            "|| exit 0\n\nexport GDK_PIXBUF_MODULEDIR="),
        "update_mime_database": (
            'echo "Updating MIME database... this may take a while."',
            "command -v update-mime-database >/dev/null 2>&1 || exit 0\n\n"
            'echo "Updating MIME database... this may take a while."'),
        "update_gtk_icon_cache": (
            "# Update native pixbuf loaders",
            "[ -d $D/usr/share/icons ] || exit 0\n\n"
            "# Update native pixbuf loaders"),
    }
    changed = 0
    base = os.path.join(ROOT, "openembedded-core", "scripts",
                        "postinst-intercepts")
    for name, (old, new) in guards.items():
        path = os.path.join(base, name)
        if not os.path.isfile(path):
            continue
        with open(path, encoding="utf-8", errors="ignore") as fh:
            src = fh.read()
        if old in src and new not in src:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(src.replace(old, new, 1))
            changed += 1
    return changed


def main():
    changed = 0
    for layer in LAYERS:
        base = os.path.join(ROOT, layer)
        for dirpath, _, files in os.walk(base):
            for name in files:
                if name.endswith((".bb", ".inc", ".bbclass")):
                    changed += rewrite(os.path.join(dirpath, name))
    changed += fix_broken_symlinks()
    changed += fix_udev_hwdb_intercept()
    changed += fix_update_mandb_intercept()
    changed += fix_intercept_guards()
    print(f"Patched {changed} upstream files for bitbake master / SMB filesystem")


if __name__ == "__main__":
    main()
