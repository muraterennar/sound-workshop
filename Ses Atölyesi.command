#!/bin/zsh
# Çift tıklayınca Ses Atölyesi'ni açar.
cd "$(dirname "$0")" || exit 1
exec .venv/bin/python -m ses_atolyesi
