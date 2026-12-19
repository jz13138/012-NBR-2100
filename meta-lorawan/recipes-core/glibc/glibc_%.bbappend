# Allow glibc-dev to be used as a build dependency (e.g. for bindgen-based
# Rust crates like rquickjs-sys that need target libc headers).
#
# glibc-dev is only exposed via RPROVIDES in OE-core; adding it to PROVIDES
# lets recipes DEPENDS on it so the target libc headers are available in the
# sysroot at compile time.
PROVIDES += "glibc-dev virtual-libc-dev libc-dev"
