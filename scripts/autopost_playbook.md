# Instagram Android Auto-Post Playbook (Accessibility / MCP)

This playbook defines the exact step-by-step Android UI flow for AntiGem (`android_automation_mcp`) to publish a rendered Reel from `/sdcard/Movies/InstaAutoReels/` onto Instagram (`com.instagram.android`).

## Pre-Flight Checks
1. Run `python3 scripts/reel_pipeline.py --next` (or `--topic "..."`) and read the returned `reel_manifest.json`.
2. Confirm:
   - `sdcard_mp4` exists in `/sdcard/Movies/InstaAutoReels/`
   - If `media_scanned` is `false` (AntiGem's built-in Termux:API does not include `MediaScanner` unless AntiGem's Termux:API companion app is configured), you can either install/enable Termux:API or use `termux-share -a send -c video/mp4 <sdcard_mp4>` to send the video straight to Instagram Reels.
   - `full_caption` is loaded in `caption.txt` (and Android clipboard if `clipboard_ready` is `true`)
3. Call `android_get_status` to verify the phone screen is unlocked (`locked: false`).

## UI Automation Steps (`com.instagram.android`)
Always call `android_get_ui_tree` before tapping, because element IDs (`e12`, etc.) expire whenever the screen changes.

1. **Launch Instagram**:
   - `android_launch_app(package="com.instagram.android")`
   - `android_wait_for` or `android_get_ui_tree` until loaded.

2. **Verify & Switch to Target Account (`target_username` in `config.json`)**:
   - Read `target_username` from `config.json` (e.g., `<target_username>`).
   - Tap the **Profile** tab (`id=profile_tab` / `desc="Profile"`).
   - Call `android_get_ui_tree` and check the active username at the top of the Profile screen.
   - If the active username is NOT `<target_username>`, tap the top username dropdown (or long-press `profile_tab`) to open the Account Switcher, find and tap `<target_username>`, then call `android_get_ui_tree` again to confirm `<target_username>` is active.
   - **Safety guard**: If `<target_username>` is not found in the Account Switcher, **STOP immediately** and notify the user — NEVER post to another logged-in account.

3. **Open Create / Reel Composer**:
   - Look in `android_get_ui_tree` for Create button (`desc="Create"`, `id=action_bar_left_button`, or `+`).
   - Tap Create, then select the **Reel** tab at the bottom switcher (`REEL` / `Reel`) if Instagram defaults to `POST`.

4. **Pick the Rendered Reel Video**:
   - Tap the gallery/album selector dropdown if needed, or pick the newest video in **Recents** / **InstaAutoReels** (the video duration should match `manifest["duration_sec"]`).
   - Tap **Next** (`Next`).

4. **Skip/Advance Audio & Editor Screen**:
   - On the Reel editor screen, tap **Next** (`Next` / right-arrow button) to go to the Share / Caption screen.
   - *(Optional)* If a popup dialog appears (e.g., "Introducing...", "Turn on...", "Not now"), dismiss it first (`Not now` / `OK` / `Skip`).

5. **Enter Caption & Hashtags**:
   - Call `android_get_ui_tree` and find the editable caption field (`Write a caption...` or `Add a caption...`).
   - Call `android_type_text(element_id=<caption_box_id>, text=manifest["full_caption"])`.
   - Dismiss keyboard if needed (`android_press_key` BACK or tap neutral header) so the **Share** button is visible.

6. **Publish Immediately**:
   - Call `android_get_ui_tree` to locate the **Share** button (usually bottom primary blue button labeled `Share`).
   - Tap **Share** (`android_tap`).
   - Wait 5–10 seconds and verify upload starts / completes via `android_get_ui_tree` / `android_screenshot`.

7. **Mark Queue Item Posted**:
   - If the Reel came from `topics_queue.json`, run:
     `python3 scripts/reel_pipeline.py --mark-posted <job_id>`
