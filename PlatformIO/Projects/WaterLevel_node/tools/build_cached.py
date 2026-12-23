#!/usr/bin/env python3
"""Build away from cloud-backed Documents. Never uploads or opens a serial port."""
import argparse
import pathlib
import shutil
import subprocess

root = pathlib.Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument('--env', choices=['water_parent','water_child_1','water_child_2','water_child_2_22dbm','water_child_1_test','water_child_2_test','water_child_1_awake','water_child_2_awake','water_sensor_test'], action='append')
args = parser.parse_args()
cache = pathlib.Path.home() / 'Library/Caches/WaterLevel/production-build'
cache.mkdir(parents=True, exist_ok=True)
for name in ['src','include']:
    target=cache/name
    if target.exists(): shutil.rmtree(target)
    shutil.copytree(root/name,target)
shutil.copy2(root/'platformio.ini',cache/'platformio.ini')
pio = pathlib.Path.home()/'.platformio/penv/bin/pio'
cmd=[str(pio),'run','-d',str(cache)]
for env in args.env or ['water_parent','water_child_1','water_child_2']: cmd.extend(['-e',env])
raise SystemExit(subprocess.run(cmd).returncode)
