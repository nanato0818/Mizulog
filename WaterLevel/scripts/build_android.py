#!/usr/bin/env python3
"""Build a privately distributed Mizulog APK with a persistent release signature."""
import argparse, os, pathlib, secrets, shutil, subprocess, json, re

root = pathlib.Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument('--build-number', type=int, required=True, help='Increase after each distributed APK')
args = parser.parse_args()
if args.build_number < 1: parser.error('build number must be positive')
config = root / 'android/app/google-services.json'
if not config.exists(): raise SystemExit('Firebase configuration missing: android/app/google-services.json')
data = json.loads(config.read_text())
assert any(c['client_info']['android_client_info']['package_name']=='jp.ac.yuge.water_level' for c in data['client']), 'Wrong Firebase app'
keydir = pathlib.Path.home() / 'Library/Application Support/Mizulog/android-signing'
keydir.mkdir(parents=True, exist_ok=True); keydir.chmod(0o700)
props = keydir / 'key.properties'
keystore = keydir / 'mizulog-release.jks'
java = pathlib.Path('/Applications/Android Studio.app/Contents/jbr/Contents/Home')
if not props.exists():
    if keystore.exists(): raise SystemExit('Keystore exists without properties. Restore the original properties; do not replace the key.')
    password = secrets.token_urlsafe(36)
    env = {**os.environ, 'MIZULOG_STORE_PASSWORD': password}
    subprocess.run([str(java/'bin/keytool'), '-genkeypair', '-keystore', str(keystore), '-storetype', 'PKCS12',
                    '-alias','mizulog', '-keyalg','RSA', '-keysize','3072', '-validity','10000',
                    '-dname','CN=Mizulog Android Release', '-storepass:env','MIZULOG_STORE_PASSWORD',
                    '-keypass:env','MIZULOG_STORE_PASSWORD'], env=env, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    props.write_text(f'storeFile={keystore}\nstorePassword={password}\nkeyAlias=mizulog\nkeyPassword={password}\n')
    props.chmod(0o600); keystore.chmod(0o600)
if not keystore.exists(): raise SystemExit('Signing key missing. Restore original key; do not create a replacement.')
flutter = pathlib.Path.home()/'development/flutter/bin/flutter'
env = {**os.environ, 'MIZULOG_ANDROID_SIGNING':str(props)}
subprocess.run([str(flutter),'build','apk','--release',f'--build-number={args.build_number}'],cwd=root,env=env,check=True)
built = root/'build/app/outputs/flutter-apk/app-release.apk'
subprocess.run([str(pathlib.Path.home()/'Library/Android/sdk/build-tools/36.0.0/apksigner'),'verify',str(built)],check=True)
version = re.search(r'^version:\s*([^+\s]+)',(root/'pubspec.yaml').read_text(),re.M).group(1)
out = root/f'output/android/Mizulog-{version}-{args.build_number}.apk'
out.parent.mkdir(parents=True,exist_ok=True)
shutil.copy2(built,out)
print(f'APK: {out}\nKeep the signing directory safe for future updates: {keydir}')
