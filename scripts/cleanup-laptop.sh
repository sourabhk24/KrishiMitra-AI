#!/usr/bin/env bash
# ============================================================
# KrishiMitra AI — remove everything this project put on this machine.
#
#   bash scripts/cleanup-laptop.sh          # DRY RUN: only lists what would be removed
#   bash scripts/cleanup-laptop.sh --run    # asks y/N before EACH step
#
# Push your work to GitHub first; the last step deletes the local folder.
# ============================================================
set -uo pipefail

RUN=false
[[ "${1:-}" == "--run" ]] && RUN=true

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$SCRIPT_DIR/.." && pwd)"           # .../Farming/KrishiMitra-AI
WORKSPACE="$(dirname "$REPO")"                  # .../Farming
CLAUDE_PROJECT_DIR="$HOME/.claude/projects/$(echo "$WORKSPACE" | sed 's#/#-#g')"
CLAUDE_TMP_GLOB="/tmp/claude-$(id -u)/$(echo "$WORKSPACE" | sed 's#/#-#g')*"

bold() { printf '\n\033[1m%s\033[0m\n' "$*"; }
step() {  # step "description" command...
  local desc="$1"; shift
  bold "• $desc"
  echo "    \$ $*"
  if ! $RUN; then return 0; fi
  read -r -p "    Do this? [y/N] " ans
  if [[ "$ans" =~ ^[Yy]$ ]]; then
    "$@" && echo "    ✔ done" || echo "    ✘ failed (continuing)"
  else
    echo "    – skipped"
  fi
}

$RUN && echo "RUN MODE: you will be asked before each step." \
     || echo "DRY RUN: nothing will be changed. Re-run with --run to actually clean up."

# ---- 0. safety check: unpushed or uncommitted work
bold "Checking git status of $REPO"
if git -C "$REPO" rev-parse --git-dir >/dev/null 2>&1; then
  dirty=$(git -C "$REPO" status --porcelain --untracked-files=no)
  unpushed=$(git -C "$REPO" log --branches --not --remotes --oneline)
  [[ -n "$dirty" ]] && echo "  ⚠ Uncommitted changes:" && echo "$dirty" | sed 's/^/      /'
  [[ -n "$unpushed" ]] && echo "  ⚠ Commits NOT pushed to GitHub:" && echo "$unpushed" | sed 's/^/      /'
  [[ -z "$dirty$unpushed" ]] && echo "  ✔ everything is committed and pushed"
fi

# ---- 1. Docker: container, network, data, image
if command -v docker >/dev/null 2>&1; then
  step "Stop and remove the database container + network" \
       docker compose -f "$REPO/backend/docker-compose.yml" down -v
  step "Remove the Postgres image postgres:16 (~670 MB; skip if other projects use it)" \
       docker rmi postgres:16
fi

# ---- 2. Python
step "Remove the Python virtualenv ($REPO/.venv)" rm -rf "$REPO/.venv"
step "Purge pip's download cache (~/.cache/pip — shared with any other Python work)" \
     rm -rf "$HOME/.cache/pip"

# ---- 3. Claude Code data for this project
step "Remove Claude Code memory + chat history for this project ($CLAUDE_PROJECT_DIR)" \
     rm -rf "$CLAUDE_PROJECT_DIR"
step "Remove Claude Code temp files for this project ($CLAUDE_TMP_GLOB)" \
     bash -c "rm -rf $CLAUDE_TMP_GLOB"

# ---- 4. Google Apps Script login (clasp)
if [[ -f "$HOME/.clasprc.json" ]]; then
  step "Log clasp out of your Google account (removes ~/.clasprc.json)" rm -f "$HOME/.clasprc.json"
fi

# ---- 5. GitHub CLI (installed for this project with `sudo snap install gh --classic`)
if command -v gh >/dev/null 2>&1; then
  step "Log the GitHub CLI out (deletes its saved token)" gh auth logout --hostname github.com
  step "Remove the GitHub CLI config (~/.config/gh)" rm -rf "$HOME/.config/gh"
  if snap list gh >/dev/null 2>&1; then
    step "Uninstall the GitHub CLI snap (asks for your sudo password)" sudo snap remove gh
  else
    step "Uninstall the GitHub CLI (asks for your sudo password)" sudo apt remove -y gh
  fi
fi

# ---- 6. Other GitHub credentials (only listed — remove manually if they were added for this project)
bold "GitHub credentials (check manually)"
[[ -f "$HOME/.git-credentials" ]] && echo "  ~/.git-credentials exists → remove the github.com line if it is yours"
echo "  Also check your OS keyring / browser for a saved GitHub login."

# ---- 7. Finally the project folder itself (includes backend/.pgdata database files)
step "DELETE the whole project folder $WORKSPACE (code, .venv, database files)" rm -rf "$WORKSPACE"

bold "Finished."
$RUN || echo "This was a dry run — nothing was changed."
