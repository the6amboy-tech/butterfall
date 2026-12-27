// Build-time extraction of Opensky's pure desktop grammar. No Electron,
// network, model, native driver, or child process in the parsing context.
const fs = require("node:fs"), path = require("node:path"), vm = require("node:vm");
const root = path.resolve(__dirname, "..");
const src = path.join(root, "vendor/opensky/app");
const out = path.join(root, "src/butterfall");
const load = name => fs.readFileSync(path.join(src, name), "utf8");
const phrasebook = JSON.parse(load("phrases.json"));
const dependencies = {"./windows-apps":{windowsApps:[]}, "./phrases.json":phrasebook};
function grammar(mod, expose="") {
  const ctx = {module:{exports:{}}, process:{platform:"darwin"},
    require(id){ if(!Object.hasOwn(dependencies,id)) throw Error(id);return dependencies[id]; }};
  vm.runInNewContext(load(mod+".js")+"\n"+expose, ctx, {filename: mod,timeout:250,contextCodeGeneration:{strings:false,wasm:false}});
  return dependencies["./"+mod]=ctx.module.exports;
}
grammar("controls/cost");
const lang=grammar("languages");
const shortcuts=grammar("shortcuts","Object.assign(module.exports,{keys,navigation});");
const parser=grammar("commands","Object.assign(module.exports,{aliases,aliasKeys});");
const keys={}, pcKeys={};
const base=[...Object.keys(shortcuts.keys), ...Object.keys(shortcuts.navigation)];
for(const phrase of base){
  const step=parser.local(phrase,"en","darwin");
  if(step?.action!=="press") throw Error(phrase);
  keys[phrase]=step.text;
  const pc=parser.local(phrase,"en","win32");
  if(pc?.action!=="press") throw Error(phrase);
  pcKeys[phrase]=pc.text.replace(/^primary[+]/,"ctrl+");
}
const apps={};
for (const name of [...Object.keys(parser.programs),...parser.folders,...Object.keys(parser.aliases)]){
  const step=parser.local("open "+name,"en","darwin");
  if (step?.action!=="open") continue;
  apps[name]=parser.programs[step.text]?.[0] || (step.text==="videos"?"Movies":step.text);
}
const commands={}; const stops=new Set();
for (const [code,row] of Object.entries(phrasebook)){
  for (const value of [row.stop].flat()) {if(!lang.spokenStop(value))throw Error(value);stops.add(value);}
  for (const kind of ["up","down","browser","calculator"]){
    for (const phrase of [row[kind]].flat()){
      const step=parser.local(phrase,"auto","darwin");
      if(!step || !["open","scroll"].includes(step.action)) throw Error(phrase);
      commands[phrase]=kind;
    }
  }
}
const data={version:JSON.parse(load("../package.json")).version,languages:Object.keys(phrasebook),keys,pcKeys,aliases:parser.aliasKeys,apps,commands,stops:[...stops]};
fs.writeFileSync(path.join(out,"opensky.json"),JSON.stringify(data,null,2)+"\n");
fs.copyFileSync(path.join(src,"../LICENSE"),path.join(out,"OPENSKY-LICENSE.txt"));
console.log({version:data.version,languages:data.languages.length,keys:base.length,apps:Object.keys(apps).length,phrases:Object.keys(commands).length,stops:stops.size});
