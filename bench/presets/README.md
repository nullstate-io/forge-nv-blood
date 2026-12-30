# Cyberpunk 2077 Presets

Both preset files start as placeholders (`"_placeholder": true`). `bench.py run` refuses to run any profile whose preset is still a placeholder.

## One-Time Template Capture (During GPU Window)
```bash
python3 bench/bench.py capture-template
```
This launches Cyberpunk 2077 (`1091500`) once so Proton generates `UserSettings.json`, then copies it to `bench/presets/cp2077-template.json`.

## Keys to Set Before Removing `"_placeholder"`
Copy `cp2077-template.json` to each target file and set:

### `cp2077-4k-rt.json`
- **Resolution:** `3840x2160` (`Video/Display` -> `Resolution`)
- **WindowMode:** Fullscreen
- **VSync:** `Off` (`MaxFPS` uncapped / `Off`)
- **RT Preset:** `Ray Tracing: Ultra`
- **DLSS Super Resolution:** `Quality`
- **DLSS Frame Generation:** `Off`

### `cp2077-1080p-low.json`
- **Resolution:** `1920x1080`
- **WindowMode:** Fullscreen
- **VSync:** `Off` (`MaxFPS` uncapped / `Off`)
- **Quick Preset:** `Low` (RT `Off`)
- **DLSS Super Resolution:** `Off`
- **DLSS Frame Generation:** `Off`
