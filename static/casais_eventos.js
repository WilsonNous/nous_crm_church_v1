document.querySelectorAll(".inscricao").forEach(form=>form.addEventListener("submit",async e=>{
 e.preventDefault();const btn=form.querySelector("button"),msg=form.querySelector("[role=status]");btn.disabled=true;
 try{const data=Object.fromEntries(new FormData(form));data.evento_id=Number(form.dataset.evento);data.consentimento=form.elements.consentimento.checked;
 const res=await fetch("/api/public/casais/eventos/inscrever",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(data)});const json=await res.json();msg.textContent=res.ok?json.message:json.error;if(res.ok)form.reset();
 }catch{msg.textContent="Não foi possível concluir a inscrição.";}finally{btn.disabled=false;}
}));