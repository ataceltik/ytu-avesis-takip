#!/usr/bin/env bash
set -euo pipefail

TARGET="${1:-all}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SRC="$SCRIPT_DIR/skills/avesis-takip"

install_to() {
  local dest="$1"
  mkdir -p "$(dirname "$dest")"
  rm -rf "$dest"
  cp -R "$SRC" "$dest"
  echo "Kuruldu: $dest"
}

case "$TARGET" in
  all)
    install_to "$HOME/.gemini/config/skills/avesis-takip"
    install_to "$HOME/.claude/skills/avesis-takip"
    install_to "$HOME/.codex/skills/avesis-takip"
    ;;
  antigravity) install_to "$HOME/.gemini/config/skills/avesis-takip" ;;
  claude)      install_to "$HOME/.claude/skills/avesis-takip" ;;
  codex)       install_to "$HOME/.codex/skills/avesis-takip" ;;
  *)
    echo "Kullanim: ./install.sh [all|antigravity|claude|codex]"
    exit 1
    ;;
esac

echo ""
echo "Tamamlandi! Simdi ajanina 'avesis kur' yazarak soru-cevap kurulumunu baslatabilirsin."
