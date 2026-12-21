#!/bin/sh
# One-step setup.
#   ./install.sh          build the app, create ~/.ops-kit with an empty tasks.json if it doesn't exist
#   ./install.sh --demo   also fill ~/.ops-kit-demo with made-up data and open the app on it
# Touches nothing outside this repo, ~/.ops-kit and ~/.ops-kit-demo. No sudo, no network.
set -eu
KIT=$(cd "$(dirname "$0")" && pwd)
PY=${PYTHON:-/usr/bin/python3}

"$PY" -c 'import sys; assert sys.version_info >= (3, 9), "need Python 3.9+"' || exit 1
command -v swiftc >/dev/null || { echo "需要 Xcode 命令行工具：xcode-select --install"; exit 1; }

APP=$(sh "$KIT/app/build.sh")
echo "✓ 编译好了：$APP"

HOME_DIR=${OPSKIT_HOME:-$HOME/.ops-kit}
if [ ! -e "$HOME_DIR/tasks.json" ]; then
  mkdir -p "$HOME_DIR"
  cp "$KIT/templates/tasks.example.json" "$HOME_DIR/tasks.json"
  echo "✓ 建了 $HOME_DIR/tasks.json（照着改成你自己的任务）"
fi
if [ "$PY" != /usr/bin/python3 ] && [ ! -e "$HOME_DIR/app.json" ]; then
  printf '{"python": "%s"}\n' "$PY" > "$HOME_DIR/app.json"
fi

if [ "${1:-}" = "--demo" ]; then
  OPSKIT_HOME="$HOME/.ops-kit-demo" "$PY" -I "$KIT/demo/make_demo_data.py"
  open "$APP" --args --home "$HOME/.ops-kit-demo"
  echo "✓ 用演示数据打开了。真用的时候直接 open \"$APP\"（读 ~/.ops-kit）"
else
  echo "下一步：看 README「接上你自己的任务」一节，然后 open \"$APP\""
fi
