# Instagram Browser Auto-Post Playbook (`browser_mcp`, Desktop Mode)

This playbook publishes a rendered Reel MP4 directly through AntiGem's in-app browser (`browser_mcp`) on `https://www.instagram.com/` in Desktop mode — without opening the Instagram Android app on screen.

## Pre-Flight
1. Read `reel_manifest.json` (contains `local_mp4`, `full_caption`, `duration_sec`, `job_id`).
2. Open or reuse the in-app browser tab (`browser_list_tabs`).
3. Ensure Desktop mode:
   `browser_set_view_mode(tab_id=..., desktop_mode=true, mode="desktop")`
4. Navigate to `https://www.instagram.com/`.

## Verification & Upload Steps
1. **Verify Logged-In Account (`<target_username>`)**:
   - Call `browser_read_page(filter="interactive")` on `https://www.instagram.com/`.
   - If `"Log in"` / login form appears instead of the home sidebar (`Home`, `Create`, `Profile`), STOP and alert the user to sign into `<target_username>` in the in-app browser (or complete 2FA/CAPTCHA if prompted).
   - Confirm the Profile link (`href="/<target_username>/"` or Profile text) matches `target_username` from `config.json`. If another account is logged in, switch accounts or STOP and alert the user.

2. **Open Create Dialog & Upload Reel Video**:
   - Click **New postCreate** (`Create`) in the left sidebar using `browser_computer(action="left_click", ref=...)`.
   - Click **Post** (`link "Post"`).
   - Use `browser_upload_file(ref=..., file_paths=[manifest["local_mp4"]])` targeting `button "Select From Device"`.
   - If a `"Video posts are now shared as reels"` modal appears, dismiss it by clicking `button "OK"`.

3. **Crop / Trim / Caption / Share**:
   - On the Crop screen, click `button "Select Crop"` -> click `button "9:16"`, then click `button "Next"`.
   - On the Edit/Trim screen, click `button "Next"`.
   - On the **Create new post** / Caption screen:
     - Call `browser_read_page(filter="interactive")` to find `textbox "Add a caption..."`.
     - Set caption + hashtags using `browser_form_input(ref=..., value=manifest["full_caption"])`.
   - Click `button "Share"`.

4. **Confirm Upload & Mark Queue Posted**:
   - Wait (`browser_computer(action="wait", duration=10)` in a loop as needed, up to ~40s) and verify via `browser_computer(action="screenshot")` that `"Your reel has been shared."` appears (not still `"Sharing"`).
   - Run `python3 /data/user/0/ai.antigem/files/home/projects/insta-reel-automation/scripts/reel_pipeline.py --mark-posted <job_id>`.
