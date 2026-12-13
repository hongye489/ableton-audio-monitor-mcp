inlets=1; outlets=0;
mgraphics.init();
mgraphics.relative_coords=0;
mgraphics.autofill=0;
var g=mgraphics, slot=0, rate=0, buffered=0, levels=[-90,-90], peak=[-90,-90], holds=[0,0];
var ink=[.92,.95,.96], secondary=[.58,.66,.73], mint=[.33,.89,.76], amber=[1,.73,.35], red=[1,.38,.33];
function list(id,sr,seconds,l,r) {
  slot=id; rate=sr; buffered=sr?seconds:0;
  for(var i=0;i<2;i++) {
    var db=sr?Math.max(-90,20*Math.log10(Math.max(.00001,i?r:l))):-90;
    levels[i]=Math.max(db,levels[i]-3);
    if(db>=peak[i] || --holds[i]<=0) {peak[i]=db;holds[i]=10;}
  }
  g.redraw();
}
function color(c) {g.set_source_rgb(c[0],c[1],c[2]);}
function rect(x,y,w,h,c) {color(c);g.rectangle(x,y,w,h);g.fill();}
function label(value,x,y,size,c,bold,align) {
  color(c);g.select_font_face('Arial','normal',bold?'bold':'normal');g.set_font_size(size);
  var s=String(value);g.move_to(align?x-g.text_measure(s)[0]:x,y);g.show_text(s);
}
function paint() {
  rect(0,0,270,169,[.063,.082,.106]);
  label('AUDIO MONITOR',14,24,14,ink,1);
  label(slot?'TAP 0'+slot:'NO TAP',255,23,11,slot?mint:amber,1,true);
  rect(14,35,242,1,[.18,.22,.26]);
  var marks=[-60,-36,-24,-12,-6,0];
  for(var n=0;n<marks.length;n++) {
    var mark=marks[n];label(mark,36+(mark+60)*2.85,52,9,secondary,0,true);
  }
  for(var ch=0;ch<2;ch++) {
    var y=60+ch*21;
    label(ch?'R':'L',14,y+10,11,secondary,1);
    for(var j=0;j<60;j++) {
      rect(30+2.85*j,y,2.25,11,j-60<levels[ch]?(j>=59?red:j>=54?amber:mint):[.16,.21,.25]);
    }
    label(peak[ch]<-80?'—':peak[ch].toFixed(1),255,y+10,12,peak[ch]>=0?red:ink,1,true);
  }
  label(rate?(rate/1000)+' kHz   /   STEREO':'DSP IDLE',14,117,11,rate?mint:amber,1);
  label('PEAK   dBFS',255,117,10,secondary,0,true);
  rect(14,130,242,3,[.16,.21,.25]); rect(14,130,242*buffered/30,3,mint);
  label('RAM BUFFER',14,154,10,secondary,1);
  label(buffered+' / 30 s',255,154,11,ink,1,true);
}
