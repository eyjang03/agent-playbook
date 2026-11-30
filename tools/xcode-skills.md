# Apple skills for Xcode projects

Apple ships skills with Xcode 27. Select the ones that fit the project.

| Skill | When to use it |
|---|---|
| `swiftui-specialist` | Review or implement SwiftUI views, navigation and state. |
| `xctrace` | Profile an app with Instruments and inspect its traces. |
| `device-interaction` | Check app behavior on a device or simulator using Xcode's tools. |

Use the person's installed Xcode on their Mac. Check `xcodebuild -version` and `xcrun agent skills export --help`. Export to an empty temporary folder. Apple documents the export in [What’s new in SwiftUI](https://developer.apple.com/videos/play/wwdc2026/269/?time=1145).

```sh
export_dir=$(mktemp -d)
xcrun agent skills export --output-dir "$export_dir"
```

Check that the selected folder contains `SKILL.md`. Choose a destination in each app where the person wants it. Check the app's existing skills first, including linked and plugin-managed copies.

| Scope | Codex | Claude Code |
|---|---|---|
| This project | `.agents/skills` in the project | `.claude/skills` in the project |
| This user's CLI profile | `skills` in the Codex home (normally `~/.codex`) | `skills` in the Claude config directory (normally `~/.claude`) |

For example, copy one complete skill with its references into the user's Codex profile. The copy stops if that name already exists. Substitute the selected skill and directory for other choices.

```sh
python3 - "$export_dir/swiftui-specialist" "${CODEX_HOME:-$HOME/.codex}/skills/swiftui-specialist" <<'PY'
from pathlib import Path
from shutil import copytree
import sys

source, target = map(Path, sys.argv[1:])
if not (source / "SKILL.md").is_file():
    sys.exit(f"Skill missing from this Xcode export: {source.name}")
copytree(source, target)
PY
```

Open a fresh session in the chosen app and look up the skill by name. After an Xcode upgrade, compare a fresh export with any existing copy before updating it.

For device interaction, check that the app can list the Xcode bridge's live tools. If the person wants to connect the bridge, follow Apple's settings and registration steps for their app. Use the tool names and argument schemas returned by their installed bridge. [Apple's external agent setup](https://developer.apple.com/documentation/xcode/giving-external-agents-access-to-xcode)
