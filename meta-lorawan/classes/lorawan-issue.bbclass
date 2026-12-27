# Rewrite /etc/issue (login banner) with the project branding and the
# short HEAD hash of this layer's repository instead of the Poky
# distribution name and snapshot version. Example:
#   012-NBR-2100 · Service Tool 5d026d4 odroid-n2plus /dev/ttyAML0
# A "-dirty" suffix is appended when tracked files have uncommitted
# modifications.

python lorawan_issue_postprocess() {
    import os
    import subprocess

    rootfs = d.getVar('IMAGE_ROOTFS')
    if not rootfs:
        return

    # This class lives in <repo>/meta-lorawan/classes/
    thisdir = d.getVar('THISDIR') or ''
    repo = os.path.dirname(os.path.dirname(thisdir))

    name = '012-NBR-2100 \u00b7 Service Tool'
    rev = ''
    try:
        rev = subprocess.check_output(
            ['git', '-C', repo, 'rev-parse', '--short', 'HEAD'],
            text=True, stderr=subprocess.STDOUT).strip()
        dirty = subprocess.check_output(
            ['git', '-C', repo, 'status', '--porcelain',
             '--untracked-files=no'],
            text=True, stderr=subprocess.STDOUT).strip()
        if dirty:
            rev += '-dirty'
    except Exception:
        pass

    banner = name
    if rev:
        banner += ' ' + rev
    # \n = node hostname, \l = tty line (expanded by getty at login)
    banner += ' \\n \\l\n\n'

    issue_path = os.path.join(rootfs, 'etc', 'issue')
    os.makedirs(os.path.dirname(issue_path), exist_ok=True)
    with open(issue_path, 'w') as f:
        f.write(banner)
}

ROOTFS_POSTPROCESS_COMMAND:append = " lorawan_issue_postprocess"
