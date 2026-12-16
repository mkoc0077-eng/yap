#!/usr/bin/env bash
set -euo pipefail

# JARVIS local brain setup. This is opt-in: it downloads a model only when the
# user runs this script and has enough disk/RAM. No cloud API key is requested.
if ! command -v ollama >/dev/null 2>&1; then
  echo "Ollama kurulu değil. Resmi kurulum: https://ollama.com/download"
  echo "Kurulumdan sonra bu betiği tekrar çalıştırın."
  exit 2
fi

MODEL="${JARVIS_LOCAL_MODEL:-qwen3:8b}"
echo "JARVIS yerel beyni için model hazırlanıyor: ${MODEL}"
ollama pull "${MODEL}"
echo "Hazır. JARVIS varsayılan olarak yerel beyni kullanacak."
echo "Daha güçlü bilgisayarda: JARVIS_LOCAL_MODEL=qwen3:14b $0"
