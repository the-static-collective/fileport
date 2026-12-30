# WATCHMAN 024–025 — clean source landing
An additive, local-only recovery experiment for Fileport. These are the authored wrappers and browser adapters, not an application upgrade, replacement catalog or deployment.

* 024 Living Witness: explicitly selected file hashes and manual count comparisons; chronology and declared dependencies remain separate from causal or intent claims. Unknown is not absence. The browser count form is independent and uses no native donor data.
* 025 Self-Tending Workshop: alternative exact duplicate grouping via the native Human Terminal lexicon, pinned ToolShed preparation and separate explicit local admission. It does not reproduce Fileport's remembered-drive/reconnect, archive catalog or media search functions. No deletions or movements.

## Reproduce with your authorized original archives
Only clean source is committed here. Native Git donor licenses could not be established at their pinned root LICENSE paths, so none are vendored here. Retrieve the originals through the existing authorized private archive/library, not through this repository. The exact SHA-256 identity of each archive is in stage_dependencies.py. Historical evidence, existing proof receipts and generated HTML are intentionally absent. No personal data, donor archives, or live databases are included.

From this directory (Python 3.10+, Node v24.24.0 for the 025 native ToolShed recipe; Linux/WSL for fcntl):
    
    python -B stage_dependencies.py 024 /path/to/WATCHMAN-024-Living-Witness.zip
    python -B stage_dependencies.py 025 /path/to/WATCHMAN-025-Self-Tending-Workshop.zip
    cd watchman024
    python -B build.py
    python -B ../offline-linux.py python -B -m unittest -v test_watch
    python -B ../offline-linux.py python -B test_field.py
    cd ../watchman025
    python -B ../offline-linux.py python -B -m unittest -v test_relief
    python -B ../offline-linux.py python -B build-browser.py
    python -B ../offline-linux.py python -B test-browser-core.py

Stage restores only pinned selected local dependencies, with no network or overwrite of differing bytes. The checked local CARPKEY archive used by 025 stays in ignored local storage; native discovery/recovery is actually executed from it. The seccomp wrapper on Linux denies socket/connect; not a general sandbox. Generated HTML and local state stay out of Git. Before transferring any reports inspect file paths and remove sensitive fields. For practical use open WATCHMAN-024-The-Living-Witness.html (manual counts), or Fileport-Relief-025.html (fresh selected local file snapshots only). No deletion or background scanning.

## Native explicit local usage
024 create scope with a separate stable anchor:
    
    python -B watchman024/watch.py init-files /selected/folder anchor.txt scope.json --file report.txt
    python -B watchman024/watch.py scan scope.json /selected/folder earlier.json
    python -B watchman024/watch.py scan scope.json /selected/folder later.json
    python -B watchman024/watch.py compare scope.json earlier.json later.json comparison.json

Use fresh output paths outside the inspected folder. The anchor does not authenticate the physical disk. Bound/unknown/symlink cases are held; observation is not proof of deletion, misdeed, or restoration.

025 prepare a candidate and inspect its exact build/review receipt, admit only upon your explicit choice:
    
    python -B watchman025/relief.py --home /local/separate/relief-state prepare --confirm
    python -B watchman025/relief.py --home /local/separate/relief-state admit <returned-build-id> --confirm
    python -B watchman025/relief.py --home /local/separate/relief-state scan --folder /selected/folder --out /local/new-report.json
    python -B watchman025/relief.py --home /local/separate/relief-state withdraw <returned-build-id> --confirm

Only user-authorized ordinary folders. Keep registry and report outside scope. Do not treat duplicates as independent backups. This is not a hardened hostile/concurrently changing filesystem sandbox, and no automatic repair or deletion occurs.

## Source ancestry
Original 024 and 025 envelopes remain unmodified. 024 native Git identities are recorded in watchman024/GIT-DONORS.json. The clean watch.py does not check unrelated historical ancestry: exact donor hash checks remain mandatory. The 024 browser source omits the original proof panels, and its test uses synthetic fixture scope. 025 retains the original local wrappers, exact native dependency and catalog checks, with only required pins carried; generated proof data is not committed.

025 Human Terminal pinned commit ef102e8a2739ccffec4c87cba95cbc9b53672cde / Git blob b9dbaaf981bf2f71cde97d5308759efa423d6b43. Original ToolShed pinned commit 65fb7eea5ec8891a3b56bc47f9387e56f97961bc / blob 7cb239d6de0a764faed2fb419ecbf22205840f5f; original private 025 carries a checked local fixed-allowlist adapter. This landing references, rather than republishes, those dependencies.
