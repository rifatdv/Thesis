#!/usr/bin/env bash
# Re-creates the Colab experiment venv after a runtime reset (docs/DECISION_LOG.md D-001).
# Versions are pinned to F:\Solar-Intelligence\.venv, except torch (CUDA build; 2.15.0 has no cu130 wheel).
set -euo pipefail
export MPLBACKEND=Agg   # do not inherit the Colab inline backend
V=/content/si-venv
if [ ! -x "$V/bin/python" ] || ! "$V/bin/python" -c "import requests, pvlib, pyarrow, openpyxl" 2>/dev/null; then
  pip install -q uv
  uv venv -q --clear --python 3.12 "$V"
  uv pip install -q --python "$V/bin/python" torch==2.14.1 --index-url https://download.pytorch.org/whl/cu130
  uv pip install -q --python "$V/bin/python" numpy==2.5.5 pandas==3.1.1 scikit-learn==1.9.1 xgboost==3.4.1 \
    transformers==5.24.0 scipy==1.18.1 matplotlib==3.11.2 pymupdf==2.1 requests==2.34.2 pvlib==0.16.1 pyarrow==26.0.1 openpyxl==3.1.5 pytest
fi
"$V/bin/python" -c "import sys,torch,transformers,xgboost,sklearn,pandas,numpy,scipy;print(sys.version.split()[0],'torch',torch.__version__,'cuda',torch.cuda.is_available(),'tf',transformers.__version__,'xgb',xgboost.__version__,'skl',sklearn.__version__,'pd',pandas.__version__,'np',numpy.__version__,'scipy',scipy.__version__)"
