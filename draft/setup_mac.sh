#!/bin/bash
# One-time setup on the laptop (macOS or Linux): virtual environment, packages, model.
# Run from the project folder:   bash setup_mac.sh
set -e
cd "$(dirname "$0")"

if [ "$(uname)" = "Darwin" ] && ! xcode-select -p >/dev/null 2>&1; then
  echo "Installing the Xcode command line tools (needed to compile llama-cpp-python)."
  echo "Click Install in the window that opens, wait for it to finish, then run this script again."
  xcode-select --install
  exit 1
fi

if [ ! -d .venv ]; then
  python3 -m venv .venv
fi
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt     # compiling llama-cpp-python takes a few minutes

MODEL=models/Phi-4-mini-instruct-Q4_K_M.gguf
if [ ! -f "$MODEL" ]; then
  mkdir -p models
  curl -L --fail -o "$MODEL.part" \
    https://huggingface.co/unsloth/Phi-4-mini-instruct-GGUF/resolve/main/Phi-4-mini-instruct-Q4_K_M.gguf
  mv "$MODEL.part" "$MODEL"
fi

python -m pytest -q tests/test_offline.py 2>/dev/null || python tests/test_offline.py
echo
echo "Setup done. Next time just run:"
echo "  source .venv/bin/activate"
echo "  python3 database_llm.py          (or: python3 database_llm.py --web)"
