#!/usr/bin/env python3
"""Build and optionally install a signed Release app on the designated iPhone."""
import argparse
import datetime
import json
import os
from pathlib import Path
import plistlib
import shutil
import subprocess
import sys

PROJECT = Path(__file__).resolve().parents[1]
CACHE = Path.home() / 'Library' / 'Caches' / 'WaterLevel' / 'ios'
DEFAULT_DEVICE = 'F23F2927-59D8-5521-89CA-2BCD832C676B'
LOGS = PROJECT / 'output' / 'iphone'


def run(args, **kwargs):
    return subprocess.run(args, check=True, cwd=PROJECT, **kwargs)


def main():
    parser = argparse.ArgumentParser(description='WaterLevelのiPhone用Release版を準備・インストール')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--prepare', action='store_true', help='署名付きビルドだけ作成。インストールしません')
    mode.add_argument('--check-build', action='store_true', help='署名なしで実機用Releaseビルドを検証')
    parser.add_argument('--device', default=os.environ.get('WATER_DEVICE', DEFAULT_DEVICE))
    opts = parser.parse_args()
    LOGS.mkdir(parents=True, exist_ok=True)
    flutter = shutil.which('flutter')
    if flutter is None:
        fallback = Path.home() / 'development' / 'flutter' / 'bin' / 'flutter'
        if fallback.is_file():
            flutter = str(fallback)
    if flutter is None:
        raise RuntimeError('Flutterが見つかりません。FlutterをPATHに追加してください。')
    run([flutter, 'pub', 'get'])
    CACHE.mkdir(parents=True, exist_ok=True)
    # Build outside Documents so macOS/Finder metadata cannot break code signing.
    cmd = ['xcodebuild', '-workspace', 'ios/Runner.xcworkspace', '-scheme', 'Runner',
           '-configuration', 'Release', f'BUILD_DIR={CACHE}', 'FLUTTER_BUILD_MODE=release']
    if opts.check_build:
        cmd += ['-destination', 'generic/platform=iOS', 'CODE_SIGNING_ALLOWED=NO']
    else:
        device_file = LOGS / 'devices.json'
        run(['xcrun', 'devicectl', 'list', 'devices', '--json-output', str(device_file)],
            stdout=subprocess.DEVNULL)
        devices = json.loads(device_file.read_text()).get('result', {}).get('devices', [])
        target = next((d for d in devices if opts.device in
                       (d.get('identifier'), d.get('hardwareProperties', {}).get('udid'))
                       and 'Simulator' not in d.get('deviceProperties', {}).get('provider', '')), None)
        if target is None:
            raise RuntimeError('指定のiPhoneが見つかりません。接続してロックを解除してください。別端末は--deviceで指定できます。')
        destination = target.get('hardwareProperties', {}).get('udid', opts.device)
        cmd += ['-destination', f'id={destination}', '-allowProvisioningUpdates',
                '-allowProvisioningDeviceRegistration']
    log = LOGS / ('release-unsigned.log' if opts.check_build else 'release-signed.log')
    print('実機用Release版をビルドしています…', flush=True)
    with log.open('w') as stream:
        result = subprocess.run(cmd, cwd=PROJECT, stdout=stream, stderr=subprocess.STDOUT)
    if result.returncode:
        text = log.read_text(errors='replace')
        if 'No Accounts' in text or 'No profiles' in text:
            print('Xcode → Settings → Accounts でAppleアカウントにログインし、\n'
                  'Runner → Signing & Capabilities のTeamを確認してください。', file=sys.stderr)
        print(f'ビルドログ: {log}', file=sys.stderr)
        return result.returncode
    app = CACHE / 'Release-iphoneos' / 'Runner.app'
    if not app.is_dir():
        raise RuntimeError(f'ビルド結果が見つかりません: {app}')
    info = plistlib.loads((app / 'Info.plist').read_bytes())
    bundle_id = info['CFBundleIdentifier']
    metadata = {'bundle_id': bundle_id, 'configuration': 'Release', 'app_path': str(app),
                'prepared_at': datetime.datetime.now().astimezone().isoformat(),
                'signed': not opts.check_build}
    if opts.check_build:
        metadata['installed'] = False
        (LOGS / 'unsigned-build.json').write_text(json.dumps(metadata, ensure_ascii=False, indent=2))
        print('署名なしのReleaseビルドを確認しました。これはiPhoneにインストールできません。')
        return 0
    run(['codesign', '--verify', '--deep', '--strict', str(app)])
    profile_file = app / 'embedded.mobileprovision'
    if not profile_file.is_file():
        raise RuntimeError('実機用の署名プロファイルがありません。インストールを中止します。')
    profile = plistlib.loads(subprocess.check_output(['security', 'cms', '-D', '-i', str(profile_file)]))
    expiry = profile['ExpirationDate']
    if expiry <= datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None):
        raise RuntimeError('署名プロファイルの有効期限が切れています。')
    metadata['profile_expires_utc'] = expiry.isoformat() + 'Z'
    metadata['installed'] = False
    (LOGS / 'prepared-build.json').write_text(json.dumps(metadata, ensure_ascii=False, indent=2))
    print(f'署名付きRelease版: {app}\n署名の有効期限（UTC）: {expiry}')
    if opts.prepare:
        print('準備が完了しました。iPhoneへのインストールは行っていません。')
        return 0
    print('iPhoneにインストールしています…', flush=True)
    run(['xcrun', 'devicectl', 'device', 'install', 'app', '--device', opts.device,
         str(app), '--json-output', str(LOGS / 'install-result.json')])
    run(['xcrun', 'devicectl', 'device', 'process', 'launch', '--device', opts.device,
         '--terminate-existing', bundle_id, '--json-output', str(LOGS / 'launch-result.json')])
    metadata['installed'] = True
    (LOGS / 'installed-build.json').write_text(json.dumps(metadata, ensure_ascii=False, indent=2))
    print('インストールして起動しました。Macから外して使えます。')
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (RuntimeError, subprocess.CalledProcessError, OSError, KeyError, ValueError) as error:
        print(f'準備・インストールを完了できませんでした: {error}', file=sys.stderr)
        print('iPhoneの接続・ロック解除・Developer Mode・Xcodeの署名設定を確認してください。', file=sys.stderr)
        sys.exit(1)
