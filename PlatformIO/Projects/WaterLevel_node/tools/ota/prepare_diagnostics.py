#!/usr/bin/env python3
"""Prepare ONLY a telemetry validator update against an exported current CF template.
No AWS calls, deployment, credential change or OTA publication.
"""
import argparse,ast,base64,copy,json,zlib
from pathlib import Path

def unpack(source):
 if 'def validate_telemetry(' in source:return source
 for n in ast.walk(ast.parse(source)):
  if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='b64decode' and n.args:
   return zlib.decompress(base64.b64decode(ast.literal_eval(n.args[0]))).decode()
 raise ValueError('Unknown Lambda encoding')
def function(source,name):
 ns=[n for n in ast.parse(source).body if isinstance(n,ast.FunctionDef) and n.name==name]
 if len(ns)!=1:raise ValueError('Missing/duplicate '+name)
 n=ns[0];return n,'\n'.join(source.splitlines()[n.lineno-1:n.end_lineno])
def prepare(template,reference):
 t=copy.deepcopy(template);props=t['Resources']['Function']['Properties'];live=unpack(props['Code']['ZipFile'])
 n,_=function(live,'validate_telemetry');_,replacement=function(reference,'validate_telemetry')
 lines=live.splitlines(True);updated=''.join(lines[:n.lineno-1])+replacement+'\n'+''.join(lines[n.end_lineno:]);compile(updated,'index.py','exec')
 props['Code']['ZipFile']='import zlib,base64\nexec(zlib.decompress(base64.b64decode('+repr(base64.b64encode(zlib.compress(updated.encode(),9)).decode())+')))\n'
 # Prove all non-code settings (IAM, APNs, inference flag, data and routes) are untouched.
 old=copy.deepcopy(template);new=copy.deepcopy(t)
 old['Resources']['Function']['Properties']['Code']=None;new['Resources']['Function']['Properties']['Code']=None
 assert old==new
 return t
if __name__=='__main__':
 a=argparse.ArgumentParser();a.add_argument('--template',required=True,type=Path);a.add_argument('--backend',required=True,type=Path);a.add_argument('--out',required=True,type=Path);x=a.parse_args()
 x.out.write_text(json.dumps(prepare(json.loads(x.template.read_text()),x.backend.read_text()),ensure_ascii=False,indent=2)+'\n')
 print('PREPARED ONLY. Review a CloudFormation change set before deployment. No AWS changes made.')
