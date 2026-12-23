import {mkdir,cp,rm} from 'node:fs/promises';
await rm('dist',{recursive:true,force:true});await mkdir('dist');for(const p of ['index.html','mark.svg','config.json','src'])await cp(p,`dist/${p}`,{recursive:true});console.log('Built console/dist');

for(const p of ['help.html','privacy.html','support.html'])await cp(`public/${p}`,`dist/${p}`);
