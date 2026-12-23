#!/usr/bin/env python3
"""Package the existing iOS icon for Android without redesigning it."""
import hashlib, json, pathlib, shutil, subprocess
root = pathlib.Path(__file__).resolve().parents[1]
asset = root/'ios/Runner/Assets.xcassets/AppIcon.appiconset'
contents = json.loads((asset/'Contents.json').read_text())
entry = next(i for i in contents['images'] if i.get('idiom')=='ios-marketing' and i.get('size')=='1024x1024')
source = asset/entry['filename']
res = root/'android/app/src/main/res'
for density, pixels in [('mdpi',48),('hdpi',72),('xhdpi',96),('xxhdpi',144),('xxxhdpi',192)]:
    target = res/f'mipmap-{density}/ic_launcher.png'
    target.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(['sips','-z',str(pixels),str(pixels),str(source),'--out',str(target)],check=True,stdout=subprocess.DEVNULL)
original = res/'drawable-nodpi/mizulog_app_icon.png'
original.parent.mkdir(parents=True,exist_ok=True)
shutil.copy2(source,original)
adaptive = res/'mipmap-anydpi-v26'
adaptive.mkdir(parents=True,exist_ok=True)
(adaptive/'ic_launcher.xml').write_text('''<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android">
    <background android:drawable="@color/mizulog_icon_background" />
    <foreground android:drawable="@drawable/mizulog_icon_foreground" />
</adaptive-icon>
''')
(res/'drawable/mizulog_icon_foreground.xml').write_text('''<inset xmlns:android="http://schemas.android.com/apk/res/android" android:inset="18dp">
    <bitmap android:src="@drawable/mizulog_app_icon" android:gravity="fill" />
</inset>
''')
(res/'values/mizulog_icon_colors.xml').write_text('''<resources>
    <color name="mizulog_icon_background">#1091A3</color>
</resources>
''')
assert hashlib.sha256(source.read_bytes()).digest()==hashlib.sha256(original.read_bytes()).digest()
print('Android launcher icons generated from the current iOS AppIcon; original artwork preserved.')
