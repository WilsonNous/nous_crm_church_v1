const form=document.getElementById('cadastro');
form.addEventListener('submit',async e=>{
 e.preventDefault();
 const button=form.querySelector('button'),result=document.getElementById('resultado');
 button.disabled=true;result.textContent='Enviando...';
 try{
 const data=Object.fromEntries(new FormData(form));data.consentimento=form.elements.consentimento.checked;
 const res=await fetch('/api/public/casais',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
 const json=await res.json();
 result.textContent=res.ok?json.message:(json.error||'Não foi possível cadastrar.');
 if(res.ok)form.reset();
 }catch{result.textContent='Não foi possível enviar. Tente novamente.';}finally{button.disabled=false;}
});