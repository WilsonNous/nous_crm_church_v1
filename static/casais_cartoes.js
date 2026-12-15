(() => {
"use strict";
const editor=document.getElementById("editor-cartao");
if(!editor)return;
const get=id=>document.getElementById("cartao-"+id);
const canvas=get("canvas"),ctx=canvas.getContext("2d"),download=get("baixar");
let revision=0;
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
  ctx.fillStyle="#f7f3ef";ctx.fillRect(0,0,1080,1080);
  ctx.strokeStyle="#b49a65";ctx.lineWidth=3;ctx.strokeRect(25,25,1030,1030);
  ctx.fillStyle="#242022";ctx.fillRect(40,40,1000,135);
  drawText("MAIS DE CRISTO CANASVIEIRAS",68,940,32,24,1,"#ffffff");
  drawText("Ministério de Casais",112,940,30,24,1,"#ffffff");
  if(bitmap){
   const w=760,h=360,scale=Math.max(w/bitmap.width,h/bitmap.height);
   ctx.save();ctx.beginPath();ctx.rect(160,200,w,h);ctx.clip();
   ctx.drawImage(bitmap,540-bitmap.width*scale/2,380-bitmap.height*scale/2,bitmap.width*scale,bitmap.height*scale);ctx.restore();
  }else{
   ctx.strokeStyle="#b49a65";ctx.lineWidth=8;
   for(const x of [500,580]){ctx.beginPath();ctx.arc(x,370,70,0,Math.PI*2);ctx.stroke();}
  }
  drawText(nome,585,940,52,26,2,"#242022");
  drawText(msg,725,940,40,24,2,"#704451");
  drawText(verse,850,900,28,20,4,"#574c4d");
  canvas.hidden=false;download.disabled=!get("consentimento").checked;
 }catch(e){if(rev===revision)get("erro").textContent=e.message||"Não foi possível gerar a arte.";}
 finally{if(bitmap)bitmap.close();}
}
document.querySelectorAll(".gerar-cartao").forEach(button=>button.addEventListener("click",()=>{
 invalidate();editor.hidden=false;get("nome").value=button.dataset.nome.slice(0,120);
 const wedding=button.dataset.tipo==="casamento";
 const anos=Number(button.dataset.anos);
 get("mensagem").value=wedding?(anos===1?"1 ano de casamento":anos+" anos de casamento")+(button.dataset.bodas?" • Bodas de "+button.dataset.bodas:""):"Feliz aniversário!";
 get("versiculo").value=wedding?"O cordão de três dobras não se rompe com facilidade. — Eclesiastes 4:12":"O Senhor te abençoe e te guarde. — Números 6:24";
 get("foto").value="";get("consentimento").checked=false;
 editor.scrollIntoView({behavior:"smooth",block:"start"});render();
}));
["nome","mensagem","versiculo","foto","consentimento"].forEach(id=>get(id).addEventListener("input",invalidate));
get("gerar").addEventListener("click",render);
download.addEventListener("click",()=>{
 if(download.disabled||!get("consentimento").checked)return;
 const rev=revision;
 canvas.toBlob(blob=>{
  if(!blob||rev!==revision||!get("consentimento").checked)return;
  const url=URL.createObjectURL(blob),a=document.createElement("a");
  a.href=url;a.download="cartao-ministerio-de-casais.png";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
 },"image/png");
});
})();
