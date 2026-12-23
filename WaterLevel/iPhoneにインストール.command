#!/bin/zsh
set -eu
TASK_PROJECT_DIR="${0:A:h}"
cd "$TASK_PROJECT_DIR"
print 'WaterLevelをRelease版でビルドして、指定のiPhoneにインストールします。'
print 'iPhoneを接続し、ロックを解除してください。'
if /usr/bin/env python3 scripts/install_iphone.py; then
  print '完了しました。'
else
  print '完了できませんでした。画面に表示された理由とログを確認してください。'
fi
read -r '?Enterキーで閉じます。'
