# Linux package builds

These are development package builds, not a release or a claim of desktop
support. Build separately on each target distribution and architecture, using
that distribution's system Python and toolchain. The resulting native wheels
are tied to that Python minor ABI and the build distribution's C library.

Prepare an offline wheelhouse from `requirements.txt` with pip wheel. Kiwi's
model is published as a source archive; build its wheel before the offline
step. Review the inputs, their licences and provenance before distribution.
Then set `WHEELHOUSE` to its absolute path and `FONTS` to the candidate-font
subsets made by `macos/tools/prepare_fonts.py`, and run `linux/package.sh deb`
or `linux/package.sh rpm`. `FONTS=none` builds without the subsets; such a
package cannot download the full candidate fonts either, so use it only for
checks. The build needs Rust/Cargo, Python pip, and the native
package tool. It copies the system-independent engine and installs the wheels
into the package at build time. Installing the finished package does not invoke
pip or download dependencies. OS packages provide Python, GI and IBus.

The packages include the spacing model given by `MODEL` (see
`models/README.md`) and the public Kiwi model. Package files, including third-party wheel
metadata and licences, are under `/usr/lib/maimusi`; product licence notices
are under `/usr/share/doc/maimusi/licenses`. Removing a package does not
remove user-created settings. Actual desktop input, distribution compatibility,
licence completeness and package upgrade paths require separate validation.

## Installed-package desktop smoke test

After installing a locally built package in an isolated test environment, run
`packaging/linux/installed-gtk-smoke.sh` as an ordinary user. It requires
D-Bus, Xvfb, xauth, xdotool, the GTK 3 IBus module, and setxkbmap. It starts
its own temporary D-Bus and X11 session and XDG directories, verifies IBus
finds the installed component, selects it within that session, and types into
a GTK Entry. The test reads back a Hangul composition and an automatically
spaced sentence, then switches off automatic spacing in the GTK preferences
and checks that the same keystrokes leave the sentence unspaced. Each retry
uses a fresh entry. The test uses temporary settings and an X11 display
separate from the login session. For GNOME Wayland coverage, see
[Linux validation](../../linux/README.md#패키지와-검증-범위).
