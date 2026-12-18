import { mkdir,readFile,writeFile,copyFile } from 'node:fs/promises';
import { resolveTokens, appearances, brands } from '../src/tokens.mjs';
const kebab=k=>k.replace(/[A-Z]/g,m=>'-'+m.toLowerCase());
const cssVars=t=>Object.entries(t).map(([key,value])=>'--cui-'+kebab(key)+':'+value+(typeof value==='number'?'px':'')+';').join('\n');
await mkdir(new URL('../dist/',import.meta.url),{recursive:true});
let out='/* Generated from src/tokens.mjs; do not edit generated token declarations. */\n:root {\n'+cssVars(resolveTokens())+'\n}\n';
for (const appearance of Object.keys(appearances))for(const brand of Object.keys(brands)){
  out+='[data-cui-appearance="'+appearance+'"][data-cui-brand="'+brand+'"]{\n'+cssVars(resolveTokens(appearance,brand))+'\n}\n';
}
out+='\n'+await readFile(new URL('../src/components.css',import.meta.url),'utf8');
await writeFile(new URL('../dist/styles.css',import.meta.url),out);
for(const file of ['tokens.mjs','tokens.d.mts'])await copyFile(new URL('../src/'+file,import.meta.url),new URL('../dist/'+file,import.meta.url));
