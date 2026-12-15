(() => {
"use strict";
const editor=document.getElementById("editor-cartao");
if(!editor)return;
const get=id=>document.getElementById("cartao-"+id);
const canvas=get("canvas"),ctx=canvas.getContext("2d"),download=get("baixar");
let revision=0;
const sizes={1080:{top:40,photo:360,photoY:200,name:585,msg:725,verse:850,bottom:25},1350:{top:55,photo:560,photoY:225,name:810,msg:950,verse:1080,bottom:35},1920:{top:260,photo:650,photoY:440,name:1120,msg:1260,verse:1390,bottom:250}};
function invalidate(){revision++;download.disabled=true;canvas.hidden=true;}
function wrap(text,width,size,min,maxLines){
 for(let s=size;s>=min;s-=2){
  ctx.font=s+"px Arial";
  const lines=[];let line="";
  for(const word of text.split(/\s+/)){
   if(ctx.measureText(word).width>width){line=null;break;}
   const next=line?line+" "+word:word;
   if(ctx.measureText(next).width>width){lines.push(line);line=word;}else line=next;
  }
  if(line!==null){if(line)lines.push(line);if(lines.length<=maxLines)return {lines,size:s};}
 }
 throw Error("Reduza o texto para caber no cartão.");
}
function drawText(text,y,width,size,min,maxLines,color){
 const block=wrap(text,width,size,min,maxLines);
 ctx.fillStyle=color;ctx.textAlign="center";ctx.textBaseline="top";
 block.lines.forEach((line,i)=>ctx.fillText(line,540,y+i*block.size*1.22));
}
async function render(){
 invalidate();const rev=revision;get("erro").textContent="";
 const nome=get("nome").value.trim(),msg=get("mensagem").value.trim(),verse=get("versiculo").value.trim(),file=get("foto").files[0];
 let bitmap;
 try{
  if(!nome||!msg)throw Error("Preencha nome e mensagem.");
  if(file&&!get("consentimento").checked)throw Error("Confirme a autorização de uso da foto.");
  if(file){
   if(!["image/jpeg","image/png","image/webp"].includes(file.type)||file.size>8*1024*1024)throw Error("Use JPG, PNG ou WebP de até 8 MB.");
   bitmap=await createImageBitmap(file);
   if(bitmap.width*bitmap.height>24000000)throw Error("Escolha uma foto de até 24 megapixels.");
  }
  if(rev!==revision)return;
  const height=Number(get("formato").value),layout=sizes[height];
  if(!layout)throw Error("Formato inválido.");
  canvas.width=1080;canvas.height=height;
  ctx.fillStyle="#f7f3ef";ctx.fillRect(0,0,1080,height);
  ctx.strokeStyle="#b49a65";ctx.lineWidth=3;ctx.strokeRect(25,25,1030,height-50);
  ctx.fillStyle="#242022";ctx.fillRect(40,layout.top,1000,135);
  drawText("MAIS DE CRISTO CANASVIEIRAS",layout.top+28,940,32,24,1,"#ffffff");
  drawText("Ministério de Casais",layout.top+72,940,30,24,1,"#ffffff");
  if(bitmap){
   const w=900,h=layout.photo,scale=Math.max(w/bitmap.width,h/bitmap.height);
   ctx.save();ctx.beginPath();ctx.rect(90,layout.photoY,w,h);ctx.clip();
   ctx.drawImage(bitmap,540-bitmap.width*scale/2,layout.photoY+h/2-bitmap.height*scale/2,bitmap.width*scale,bitmap.height*scale);ctx.restore();
  }else{
   ctx.strokeStyle="#b49a65";ctx.lineWidth=8;
   for(const x of [500,580]){ctx.beginPath();ctx.arc(x,layout.photoY+layout.photo/2,70,0,Math.PI*2);ctx.stroke();}
  }
  drawText(nome,layout.name,940,52,26,2,"#242022");
  drawText(msg,layout.msg,940,40,24,2,"#704451");
  drawText(verse,layout.verse,900,28,20,4,"#574c4d");
  canvas.hidden=false;download.disabled=!get("consentimento").checked;
 }catch(e){if(rev===revision)get("erro").textContent=e.message||"Não foi possível gerar a arte.";}
 finally{if(bitmap)bitmap.close();}
}
document.querySelectorAll(".gerar-cartao").forEach(button=>button.addEventListener("click",()=>{
 invalidate();get("casal").value="";get("tipo").value=button.dataset.tipo==="casamento"?"casamento":"pessoal1";get("nome").value=button.dataset.nome.slice(0,250);
 const wedding=button.dataset.tipo==="casamento";
 const anos=Number(button.dataset.anos);
 get("mensagem").value=wedding?(anos===1?"1 ano de casamento":anos+" anos de casamento")+(button.dataset.bodas?" • Bodas de "+button.dataset.bodas:""):"Feliz aniversário!";
 get("versiculo").value=wedding?"O cordão de três dobras não se rompe com facilidade. — Eclesiastes 4:12":"O Senhor te abençoe e te guarde. — Números 6:24";
 get("foto").value="";get("consentimento").checked=false;
 editor.scrollIntoView({behavior:"smooth",block:"start"});render();
}));
["nome","mensagem","versiculo","foto","consentimento","formato"].forEach(id=>get(id).addEventListener("input",invalidate));
function selecionar(){
 invalidate();
 const option=get("casal").selectedOptions[0],tipo=get("tipo").value;
 const dados=option.dataset;
 if(option.value){
   get("nome").value=(tipo==="pessoal1"?dados.nome1:tipo==="pessoal2"?dados.nome2:dados.nome).slice(0,250);
 }else{get("nome").value="";}
 const anos=Number(dados.anos);
 get("mensagem").value=tipo==="casamento"?(option.value?(anos===0?"Celebrando o casamento!":anos===1?"1 ano de casamento":anos+" anos de casamento")+(dados.bodas?" • Bodas de "+dados.bodas:""):"Feliz aniversário de casamento!"):tipo==="livre"?"Que Deus abençoe vocês!":"Feliz aniversário!";
 get("versiculo").value=tipo==="casamento"?"O cordão de três dobras não se rompe com facilidade. — Eclesiastes 4:12":"O Senhor te abençoe e te guarde. — Números 6:24";
 get("foto").value="";get("consentimento").checked=false;
}
get("casal").addEventListener("change",selecionar);
get("tipo").addEventListener("change",selecionar);
get("formato").addEventListener("change",render);
get("gerar").addEventListener("click",render);
download.addEventListener("click",()=>{
 if(download.disabled||!get("consentimento").checked)return;
 const rev=revision;
 canvas.toBlob(blob=>{
  if(!blob||rev!==revision||!get("consentimento").checked)return;
  const url=URL.createObjectURL(blob),a=document.createElement("a");
  a.href=url;a.download="cartao-ministerio-de-casais-1080x"+canvas.height+".png";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
 },"image/png");
});
})();
