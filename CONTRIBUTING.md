# Contributing

Keep all retail inputs and local build products on your machine. Never attach ROMs, patches containing game data, screenshots, ZIPs, raw logs, home directories or private paths to issues. Report the platform, edition, failing step and a redacted error. Use synthetic fixtures. Never test untrusted changes against a real installation.

1. Document upstream methods, revision, scope and changes in [the porting record](yr/PORTING.md). Preserve copyright, license and date notices. Read the [license](LICENSE) and [upstream notices](NOTICE.md) first.
2. The root `.gitignore` ignores everything except named files. Review the contents of each new path before adding its exact exception. Extend the source checker only when a new kind of source is justified. Stage changes by name. Avoid force-adding files.
3. Run `python3 -B -m unittest discover -s tests -v` and `python3 -B tests/source_audit.py`. Inspect the staged diff, including any new tables, imports, license changes and workflow permissions. The checker reads the index even if working files differ.
4. After committing locally, run `make audit` from a full clone. The history check examines each reachable commit tree and compares every file in the HEAD archive against its Git blob. Review any tags and other metadata separately. Never upload contaminated history, even if the tip is clean.
5. For a trusted commit, use `python3 tests/clean_build.py` with a local installation and SNES9X_CORE. This builds the committed archive in disposable storage. Keep the resulting test data local.

The CI workflow uses synthetic tests, source checks and syntax checks against the verified upstream dependency. Run `make upstream` to reproduce the adapter checks without game files. Keep upstream downloads and intermediate C and C++ files out of Git. Git hooks are local to a checkout. Automation can catch path, format and size mistakes but cannot identify every hand-transcribed asset or determine ownership. Review every diff before sharing.

## Reproduce the checks

Use a Git clone for the history and clean-build checks. A source ZIP has no commit history.

The first three commands need no retail installation. Run them in a full clone. The third downloads the pinned upstream sources and needs a C++17 compiler.

```sh
python3 -B -m unittest discover -s tests -v
make audit
make upstream
```

For a local checkout of the pinned revision, use `python3 -B -m builder.port --decomp-dir /path/to/ra2-decomp`. The same option works with `build.py`. The [lock file](reference/upstream.sha256) lists the expected contents. If a checksum fails, check the revision and preserve any local edits before refreshing the cache.

With the [launcher dependencies](README.md#build-your-cartridge) set up and `SNES9X_CORE` exported, run the following from the repository root. Export `YR_GAME` if the installation is outside the default locations.

```sh
python3 build.py --test
.venv/bin/python -B yr/tools/check_launcher.py
python3 tests/clean_build.py --reference out/yr-snes.sfc
```

The emulator suite covers both sides and 162 setup combinations, then checks the [replays](tests/replay.py) against recorded simulation digests. The launcher check uses dummy audio and video drivers. The last command tests **committed HEAD** in a temporary directory with fresh dependencies. It checks tamper detection, compares both online and offline builds with the reference and verifies that the installed archives stayed unchanged. It needs network access even if your usual checkout can build offline.

The local report at `build/yr-snes/cartridge.json` includes the upstream revision, method list, ROM checksum and per-bank memory budget. Symbol files, test frames, the report and cartridge stay outside version control.
