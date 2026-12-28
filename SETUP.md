# Riham Ahamed — GitHub Profile Upgrade

Follow these steps once you copy these files into your `MHRAhamed/MHRAhamed` repository:

## 1. Replace Your Placeholders in `README.md`

Search for `YOUR_` in [`README.md`](README.md) and update:

- `YOUR_LINKEDIN` — your LinkedIn handle (from `linkedin.com/in/<handle>`)
- `YOUR_EMAIL@example.com` — your contact email
- `YOUR_PORTFOLIO_URL` — your live portfolio link (or remove the badge until it's live)
- `YOUR_FIVERR_USERNAME` / `YOUR_UPWORK_ID` — your freelance profile links (remove whichever you don't use)
- `YOUR_THM_USERNAME` — your TryHackMe username (enable public badge in TryHackMe → Profile → Public Profile)
- `YOUR_HTB_ID` — your numeric Hack The Box user ID (from `app.hackthebox.com/users/<id>`)
- Replace the placeholder rows in **Featured Projects** with your real pinned repos

## 2. Enable GitHub Actions Write Permissions

1. Push all files (including `.github/`) to the `main` branch of `MHRAhamed/MHRAhamed`.
2. Open **Settings → Actions → General → Workflow permissions**.
3. Select **Read and write permissions** and click **Save**.

## 3. Run the Workflow Once

1. Go to the **Actions** tab → **Update Profile Assets**.
2. Click **Run workflow** → **Run workflow**.
3. Wait ~30 seconds. It will create the `output` branch containing:
   - `github-contribution-grid-snake.svg` & `github-contribution-grid-snake-dark.svg`
   - `stats-light.svg` & `stats-dark.svg`
   - `langs-light.svg` & `langs-dark.svg`
4. From then on, it refreshes automatically **every 12 hours** and on every push to `main`.

## 4. Optional: Include Private Contributions in Stats

By default, the workflow uses `${{ secrets.GITHUB_TOKEN }}`, which counts **public** contributions automatically with zero setup. If you also want private contribution counts included:

1. Create a fine-grained or classic PAT with `read:user` (and `repo` if you want private repo stats).
2. Add it as a repository secret named `GH_STATS_TOKEN`.
3. The workflow will automatically prefer `GH_STATS_TOKEN` when present.

## 5. Local Preview of the Stats Script

You can test the SVG generator locally (Python 3, no extra packages required):

```bash
python .github/scripts/generate_stats.py --sample --output-dir preview
```
