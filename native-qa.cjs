// Load the actual .amxd in standalone Max. Only zeros are sent to the DAC.
const fs = require('node:fs'), path = require('node:path');
const boxes=[], lines=[];
function obj(id, text, x,y,ins=1,outs=[''],width=98,attrs={}) {
  boxes.push({box:{id,text,maxclass:'newobj',patching_rect:[x,y,width,22],
      numinlets:ins,numoutlets:outs.length,outlettype:outs,...attrs}});
}
function wire(src,dst,out=0,i=0) {lines.push({patchline:{source:[src,out],destination:[dst,i]}});}
const root = __dirname.replaceAll('\\','/');
const binary=root+'/dist/Ableton Audio Monitor.amxd';
const report = root+'/build/host-test.json';
obj('init','loadbang',20,20,1,['bang']);
obj('silence','sig~ 0',20,320,1,['signal']);
obj('dac','dac~ 1 2',20,360,2,[]);
wire('silence','dac');wire('silence','dac',0,1);
obj('host','amxd~ "'+binary+'" @autosave 0',140,181,3,['signal','signal','',''],510);
obj('results',undefined,160,335,1,[],260,{maxclass:'v8.codebox',filename:'none',
  code:'inlets=1; outlets=0; var state={l:[0,1,0],r:[0,1,0],dl:[0,1,0],dr:[0,1,0]};\n'+
  'function anything(v){var a=state[messagename]; if(a && ++a[0]>10){a[1]=Math.min(a[1],v);a[2]=Math.max(a[2],v)}}\n'+
  'function save(){var f=new File('+JSON.stringify(report)+',"write","TEXT");'+
  'if(f.isopen){f.eof=0; f.writestring(JSON.stringify(state)); f.close()}}',
  saved_object_attributes:{parameter_enable:0}});
for(const [idx,ch,hz,gain] of [[0,'l',997,.25],[1,'r',1723,.125]]) {
  const x=145+idx*255;
  obj('osc'+ch,'cycle~ '+hz,x,95,2,['signal']);
  obj('amp'+ch,'*~ '+gain,x,128,2,['signal']);
  obj('diff'+ch,'-~',x,215,2,['signal']);
  wire('osc'+ch,'amp'+ch);wire('amp'+ch,'host',0,idx);
  wire('amp'+ch,'diff'+ch);wire('host','diff'+ch,idx,1);
  for(const [label,id,output,offset] of [[ch,'host',idx,0],['d'+ch,'diff'+ch,0,110]]) {
    obj('peak'+label,'peakamp~ 100',x+offset,254,2,['float']);
    obj('to'+label,'prepend '+label,x+offset,288);
    wire(id,'peak'+label,output);wire('peak'+label,'to'+label);wire('to'+label,'results');
  }
}
obj('driver','adstatus driver',440,345,1,['','int']);
obj('choose',undefined,450,390,2,[''],220,{maxclass:'v8.codebox',filename:'none',
  code:`inlets=2; outlets=1;
  var drivers=[], old=-1, current=-1, changed=false;
  function clear(){drivers=[]}
  function append(){drivers.push(arrayfromargs(arguments).join(" ").trim())}
  function set(v){if(typeof v==="number") msg_int(v)}
  function msg_int(v){current=v;if(!changed) old=v}
  function begin(){var i=drivers.indexOf("NonRealTime");
    if(old>=0 && i>=0 && old!==i){changed=true;outlet(0,i)}}
  function finish(){if(changed){outlet(0,old);changed=false}}
  function logstate(){
    var f=new File("${root}/build/driver.json","write","TEXT");
    if(f.isopen){f.eof=0;f.writestring(JSON.stringify({old:old,current:current,drivers:drivers}));f.close()}
  }`,saved_object_attributes:{parameter_enable:0}});
wire('driver','choose');wire('driver','choose',1,1);wire('choose','driver');
for(const [idx,[time,target,msg]] of [[100,'driver','override 1'],[200,'driver','loadbang'],[550,'choose','begin'],
  [850,'driver','bang'],[1100,'choose','logstate'],[1300,'dac','1'],[1900,'host','open'],
  [6400,'results','save'],[18000,'dac','0'],[18500,'choose','finish'],[18900,'driver','bang'],
  [19300,'choose','logstate'],[19500,'driver','override 0']].entries()) {
  obj('d'+idx,'delay '+time,135+idx*125,20,2,['bang']);
  obj('msg'+idx,msg,135+idx*125,52,2,[''],70,{maxclass:'message'});
  wire('init','d'+idx);wire('d'+idx,'msg'+idx);wire('msg'+idx,target);
}
fs.writeFileSync(path.join(__dirname,'build','Audio Monitor QA.maxpat'),JSON.stringify({
  patcher:{fileversion:1,appversion:{major:9,minor:1,revision:5,architecture:'x64',modernui:1},
    rect:[80,80,710,415],boxes,lines}}));
