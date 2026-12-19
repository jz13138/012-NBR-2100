# glibc-locale on ZFS needs care (see also GLIBC_GENERATE_LOCALES in
# local.conf, which limits binary locales to en_US.UTF-8):
#
# * Generating all 502 locales deterministically aborts pseudo during
#   do_collect_bins_from_locale_tree: cross-localedef-hardlink hardlinks
#   identical LC_* files across locales, which pseudo's inode DB cannot
#   reconcile on ZFS ("path mismatch [2 links]" errors). With a single
#   generated locale there are no duplicate pairs to hardlink.
#
# * Do NOT generate locales via qemu-arm localedef
#   (LOCALE_GENERATION_WITH_CROSS-LOCALEDEF = "False"): those files are
#   created outside pseudo, carry host ownership, and fail sstate
#   outhashing with host-user-contamination errors. The cross-localedef
#   path runs under pseudo and records correct ownership.
LOCALE_GENERATION_WITH_CROSS-LOCALEDEF = "True"
PSEUDO_INCLUDE_PATHS .= ",${WORKDIR}/locale-tree"

# NOTE: do not try to disable pseudo for do_package here. base.bbclass
# forces do_package[fakeroot] = True in anonymous Python after bbappends
# are parsed, so a plain assignment cannot override it (and the package
# ownership manifest needs pseudo anyway). If do_package aborts with a
# pseudo "path mismatch" error after an interrupted run, fix it with a
# clean rebuild:
#   bitbake -c clean glibc-locale && bitbake glibc-locale
