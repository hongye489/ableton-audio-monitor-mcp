const fs = require('node:fs');
const path = require('node:path');
const p = {
  fileversion:1, appversion:{major:9,minor:0,revision:0,architecture:'x64',modernui:1},
  classnamespace:'box', boxes:[], lines:[], latency:0
};
function obj(id,text,x,y,width,ins,outs) {
  p.boxes.push({box:{id,text,maxclass:'newobj',numinlets:ins,numoutlets:outs.length,
    outlettype:outs,patching_rect:[x,y,width,22]}});
}
function wire(a,b,out=0,i=0) {
  p.lines.push({patchline:{source:[a,out],destination:[b,i]}});
}
// Two direct signal connections keep the tap outside the audible path.
obj('in','plugin~',25,40,65,2,['signal','signal']);
obj('out','plugout~',25,260,65,2,['signal','signal']);
for (const c of [0,1]) wire('in','out',c,c);
obj('init','loadmess 1',280,40,85,1,['int']);
obj('tick','qmetro 70',280,80,82,2,['bang']);
obj('tap','lyaudiotap~',150,120,100,2,['list']);
wire('init','tick');wire('tick','tap');wire('in','tap');wire('in','tap',1,1);
const panel=[0,0,270,169];
p.boxes.push({box:{id:'display',maxclass:'v8ui',filename:'none',numinlets:1,numoutlets:0,
  patching_rect:[150,165,270,169],presentation:1,presentation_rect:panel,border:0,
  parameter_enable:0,ignoreclick:1,textfile:{text:fs.readFileSync(path.join(__dirname,'display.js'),'utf8'),
  filename:'none',flags:0,embed:1,autowatch:0}}});
wire('tap','display');
Object.assign(p,{rect:[60,60,500,380],openrect:panel,devicewidth:panel[2],openinpresentation:1,
  description:'Stereo monitor for Ableton Audio Monitor MCP. 30 seconds in memory. Windows x64.',
  bgcolor:[0.063,0.082,0.106,1],dependency_cache:[{name:'lyaudiotap~.mxe64',type:'mx64'}]});
// ampf container, audio effect type, empty metadata, patch chunk.
const header = Buffer.alloc(32);
header.write('ampf',0); header.writeUInt32LE(4,4);
header.write('aaaameta',8); header.writeUInt32LE(4,16);
header.write('ptch',24);
const body = Buffer.from(JSON.stringify({patcher:p})+'\n\0');
header.writeUInt32LE(body.length,28);
fs.mkdirSync(path.join(__dirname,'dist'),{recursive:true});
fs.writeFileSync(path.join(__dirname,'dist','Ableton Audio Monitor.amxd'),Buffer.concat([header,body]));
console.log('Built Ableton Audio Monitor.amxd with stereo direct path');
