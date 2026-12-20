# TaskFlow on macOS

The Mac widgets (Übersicht, #22) use the same companion as KDE,
`desktop/kde-widget/bridge.py`. On macOS it keeps its files in
`~/Library/Application Support/TaskFlowWidget/`:

- `config.json`: public Supabase URL/key, companion token and port (mode `0600`)
- `state/`: session and offline cache
- `app/bridge.py`: the copy that runs at login

## Install from this checkout

Install Übersicht and open it once, then:

```bash
python3 desktop/macos/install.py
python3 desktop/macos/install.py --uninstall   # add --purge to also erase sign-in and cache
```

It reads the public Supabase URL/key from `.env.local`, copies `bridge.py`, `taskflow_ctl.py`
and `launch_agent.py` to `Application Support`, puts `taskflow.widget/` in Übersicht's widgets folder
and starts the companion. Release zips: `python3 desktop/release/build_release.py --macos --output dist`.

Widgets live in `taskflow.widget/` (`tasks.jsx`, `calendar.jsx`, `todo.jsx`, shared `lib/`). They never
`fetch()` the companion: they run `taskflow_ctl.py`, which holds the token-side of the connection.

## Start at login

`launch_agent.py` writes `~/Library/LaunchAgents/com.github.micosz.taskflow.plist`
and loads it with `launchctl`. The companion then starts at login and restarts if it stops.

```bash
python3 desktop/macos/launch_agent.py install --bridge "$HOME/Library/Application Support/TaskFlowWidget/app/bridge.py"
python3 desktop/macos/launch_agent.py uninstall
```

`config.json` must exist first; the Mac installer (#21) will create it and copy `bridge.py`.
Run the copy in `Application Support`, not the checkout: macOS can block background
processes from reading cloud-synced folders such as Google Drive.

Deadline reminders use macOS notifications. The first one may ask you to allow notifications.
