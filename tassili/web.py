"""Browser dashboard for the Tassili Cloud MVP."""
from fastapi.responses import HTMLResponse

HTML = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Tassili Cloud</title>
<style>
:root{font-family:Inter,system-ui,sans-serif;color:#172033;background:#f4f7fb}
*{box-sizing:border-box}body{margin:0}header{background:#172033;color:#fff;padding:22px 6%}
main{max-width:1180px;margin:24px auto;padding:0 18px}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:14px}
.card{background:#fff;border:1px solid #e5e9f0;border-radius:14px;padding:20px;box-shadow:0 5px 18px #17203312}
.value{font-size:28px;font-weight:750}.muted{color:#64748b}.row{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}
.row3{display:grid;grid-template-columns:2fr 1fr 1fr;gap:12px}.field{margin-bottom:10px}
label{display:block;font-size:13px;font-weight:650;margin-bottom:5px}input,select,textarea{width:100%;padding:10px;border:1px solid #d7dce5;border-radius:8px;background:#fff}
button{background:#172033;color:#fff;border:0;border-radius:9px;padding:10px 15px;cursor:pointer;font-weight:650}
button.secondary{background:#e9eef5;color:#172033}.actions{display:flex;gap:8px;flex-wrap:wrap}
#status{margin-top:10px;white-space:pre-wrap}.line{border:1px solid #e5e9f0;border-radius:10px;padding:12px;margin:8px 0}
@media(max-width:700px){.row,.row3{grid-template-columns:1fr}}
</style>
</head>
<body>
<header><h1 style="margin:0 0 4px">Tassili Cloud</h1>
<div>European e-invoicing workspace · EN 16931 · UBL · CII · Factur-X</div></header>
<main>
<section class="grid">
<div class="card"><div class="muted">Invoices</div><div id="invoices" class="value">—</div></div>
<div class="card"><div class="muted">Customers</div><div id="customers" class="value">—</div></div>
<div class="card"><div class="muted">Products</div><div id="products" class="value">—</div></div>
<div class="card"><div class="muted">Standard</div><div class="value" style="font-size:20px">EN 16931</div></div>
</section>

<section class="card" style="margin-top:16px">
<h2>Workspace</h2>
<div class="row">
<div class="field"><label>Email</label><input id="email" type="email" autocomplete="username"></div>
<div class="field"><label>Password</label><input id="password" type="password" autocomplete="current-password"></div>
</div>
<div class="row">
<div class="field"><label>Organization ID</label><input id="org" autocomplete="off"></div>
<div class="field"><label>API key (bootstrap/service)</label><input id="key" type="password" autocomplete="off"></div>
</div>
<div class="actions"><button onclick="login()">Login</button><button class="secondary" onclick="logout()">Logout</button><button class="secondary" onclick="load()">Load workspace</button><button class="secondary" onclick="newInvoice()">New invoice</button></div>
<div id="status" class="muted"></div>
</section>

<section class="card" style="margin-top:16px">
<h2>Invoice editor</h2>
<p class="muted">Create a draft, validate it, then render UBL/CII and Factur-X when valid.</p>
<div class="row">
<div class="field"><label>Invoice number</label><input id="number" value="INV-2026-0001"></div>
<div class="field"><label>Issue date</label><input id="issue_date" type="date"></div>
</div>
<div class="row">
<div class="field"><label>Seller name</label><input id="seller_name" value="Tassili Demo"></div>
<div class="field"><label>Buyer name</label><input id="buyer_name" value="Client Demo"></div>
</div>
<div class="row3">
<div class="field"><label>Line description</label><input id="description" value="Service"></div>
<div class="field"><label>Quantity</label><input id="quantity" type="number" step="0.01" value="1"></div>
<div class="field"><label>Unit price</label><input id="unit_price" type="number" step="0.01" value="100"></div>
</div>
<div class="row">
<div class="field"><label>VAT rate (%)</label><input id="vat_rate" type="number" step="0.01" value="20"></div>
<div class="field"><label>Profile</label>
<select id="profile"><option value="eu">EU / EN 16931</option><option value="fr">France</option><option value="peppol">Peppol BIS Billing</option></select>
</div>
</div>
<div class="row">
<div class="field"><label>Buyer reference</label><input id="buyer_reference"></div>
<div class="field"><label>Order reference</label><input id="order_reference"></div>
</div>
<div class="actions">
<button onclick="saveInvoice()">Save / validate</button>
<button class="secondary" onclick="renderInvoice()">Render documents</button>
</div>
<pre id="invoiceResult" class="muted"></pre>
</section>

<section class="card" style="margin-top:16px">
<h2>Customers & products</h2>
<div class="row">
<div>
<h3>Customer</h3>
<div class="field"><label>Name</label><input id="customer_name"></div>
<div class="field"><label>VAT ID</label><input id="customer_vat"></div>
<button onclick="saveCustomer()">Add customer</button>
</div>
<div>
<h3>Product</h3>
<div class="field"><label>Name</label><input id="product_name"></div>
<div class="field"><label>Unit price</label><input id="product_price" type="number" step="0.01" value="0"></div>
<button onclick="saveProduct()">Add product</button>
</div>
</div>
<pre id="masterResult" class="muted"></pre>
</section>

<section class="card" style="margin-top:16px">
<h2>Document archive</h2>
<p class="muted">Store the generated PDF/XML documents with their SHA-256 fingerprint and invoice link.</p>
<div class="row">
<div class="field"><label>Invoice ID (optional)</label><input id="archive_invoice_id"></div>
<div class="field"><label>Document type</label><select id="archive_type"><option value="invoice">Invoice</option><option value="credit-note">Credit note</option><option value="factur-x">Factur-X PDF</option><option value="ubl">UBL XML</option><option value="cii">CII XML</option><option value="other">Other</option></select></div>
</div>
<div class="field"><label>File</label><input id="archive_file" type="file"></div>
<div class="actions"><button onclick="archiveFile()">Archive document</button><button class="secondary" onclick="loadArchive()">Refresh archive</button></div>
<div id="archiveList" class="muted">Load a workspace to see archived documents.</div>
</section>

<section class="card" style="margin-top:16px">
<h2>Audit trail</h2><div id="auditList" class="muted">Load a workspace to see recent activity.</div>
</section>

<section class="card" style="margin-top:16px">
<h2>Recent invoices</h2><div id="invoiceList" class="muted">Load a workspace to see invoices.</div>
</section>
</main>
<script>
let currentId=null, accessToken=null;
function headers(){
 const h={'X-Organization-ID':document.getElementById('org').value.trim(),'Content-Type':'application/json'};
 if(accessToken) h['Authorization']='Bearer '+accessToken;
 else if(document.getElementById('key').value.trim()) h['X-API-Key']=document.getElementById('key').value.trim();
 return h;
}
function validAuth(){return (accessToken||document.getElementById('key').value.trim())&&document.getElementById('org').value.trim()}
function login(){
 const email=document.getElementById('email').value.trim(), password=document.getElementById('password').value;
 fetch('/v1/auth/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({email,password})})
 .then(async r=>{const d=await r.json();if(!r.ok)throw new Error(d.detail||'Login failed');return d})
 .then(d=>{accessToken=d.access_token;document.getElementById('org').value=d.user.organization_id;document.getElementById('password').value='';setStatus('Logged in as '+d.user.email+'.');load()})
 .catch(e=>setStatus(e.message));
}
function logout(){
 if(accessToken) fetch('/v1/auth/logout',{method:'POST',headers:{Authorization:'Bearer '+accessToken}}).catch(()=>{});
 accessToken=null;setStatus('Logged out.');
}
function setStatus(x){document.getElementById('status').textContent=x}
function today(){return new Date().toISOString().slice(0,10)}
function newInvoice(){currentId=null;document.getElementById('number').value='INV-'+Date.now();document.getElementById('issue_date').value=today();document.getElementById('invoiceResult').textContent='New draft.'}
function payload(){
 const party=n=>({name:document.getElementById(n).value.trim(),country:'FR'});
 return {number:document.getElementById('number').value.trim(),issue_date:document.getElementById('issue_date').value,
 seller:party('seller_name'),buyer:party('buyer_name'),
 lines:[{description:document.getElementById('description').value.trim(),quantity:document.getElementById('quantity').value,unit_price:document.getElementById('unit_price').value,vat_rate:document.getElementById('vat_rate').value,unit:'C62',vat_category:'S'}],
 currency:'EUR',profile:document.getElementById('profile').value,
 buyer_reference:document.getElementById('buyer_reference').value.trim()||null,
 order_reference:document.getElementById('order_reference').value.trim()||null};
}
async function load(){
 if(!validAuth()){setStatus('API key and organization ID are required.');return}
 try{
  const h=headers(), results=await Promise.all([fetch('/v1/invoices',{headers:h}),fetch('/v1/customers',{headers:h}),fetch('/v1/products',{headers:h})]);
  if(results.some(r=>!r.ok)) throw new Error('Workspace API request failed');
  const [inv,cus,prod]=await Promise.all(results.map(r=>r.json()));
  document.getElementById('invoices').textContent=inv.length;document.getElementById('customers').textContent=cus.length;document.getElementById('products').textContent=prod.length;
  renderList(inv);await loadArchive();await loadAudit();setStatus('Workspace loaded.');
 }catch(e){setStatus(e.message)}
}
function renderList(items){
 const el=document.getElementById('invoiceList'); el.textContent='';
 if(!items.length){el.textContent='No invoices yet.';return}
 items.forEach(x=>{
  const row=document.createElement('div'); row.className='line';
  const label=document.createElement('span'); label.textContent=x.number+' · '+x.status+' · '+x.profile+' ';
  const btn=document.createElement('button'); btn.className='secondary'; btn.textContent='Open';
  btn.addEventListener('click',()=>openInvoice(x.id));
  row.append(label,btn); el.appendChild(row);
 });
}
async function openInvoice(id){
 const r=await fetch('/v1/invoices/'+id,{headers:headers()});if(!r.ok){setStatus('Invoice not found');return}
 const x=await r.json(), d=x.data;currentId=x.id;
 document.getElementById('number').value=d.number;document.getElementById('issue_date').value=d.issue_date;document.getElementById('seller_name').value=d.seller.name;document.getElementById('buyer_name').value=d.buyer.name;document.getElementById('profile').value=d.profile||'eu';
 const l=d.lines[0];if(l){document.getElementById('description').value=l.description;document.getElementById('quantity').value=l.quantity;document.getElementById('unit_price').value=l.unit_price;document.getElementById('vat_rate').value=l.vat_rate}
 document.getElementById('buyer_reference').value=d.buyer_reference||'';document.getElementById('order_reference').value=d.order_reference||'';
 setStatus('Invoice '+d.number+' loaded.');
}


async function archiveFile(){
 if(!validAuth()){setStatus('Connect the workspace first.');return}
 const file=document.getElementById('archive_file').files[0];
 if(!file){setStatus('Choose a file first.');return}
 if(file.size>1024*1024){setStatus('File exceeds the 1 MB archive limit.');return}
 const bytes=new Uint8Array(await file.arrayBuffer());
 let binary='';for(let i=0;i<bytes.length;i+=0x8000)binary+=String.fromCharCode(...bytes.subarray(i,i+0x8000));
 const body={filename:file.name,mime_type:file.type||'application/octet-stream',document_type:document.getElementById('archive_type').value,invoice_id:document.getElementById('archive_invoice_id').value.trim()||null,content_base64:btoa(binary)};
 const r=await fetch('/v1/documents',{method:'POST',headers:headers(),body:JSON.stringify(body)}),d=await r.json();
 if(!r.ok){setStatus(d.detail||'Archive failed');return}
 document.getElementById('archive_file').value='';setStatus('Archived '+d.filename+'.');await loadArchive();await loadAudit();
}
async function loadArchive(){
 if(!validAuth())return;
 const r=await fetch('/v1/documents',{headers:headers()});if(!r.ok)return;
 const items=await r.json(),el=document.getElementById('archiveList');el.textContent='';
 if(!items.length){el.textContent='No archived documents yet.';return}
 items.forEach(x=>{
  const row=document.createElement('div');row.className='line';
  const label=document.createElement('span');label.textContent=x.filename+' · '+x.document_type+' · '+x.size_bytes+' bytes · '+x.sha256.slice(0,12)+'… ';
  const btn=document.createElement('button');btn.className='secondary';btn.textContent='Download';
  btn.addEventListener('click',()=>downloadArchived(x.id,x.filename,x.mime_type));
  row.append(label,btn);el.appendChild(row);
 });
}
async function downloadArchived(id,name,type){
 const r=await fetch('/v1/documents/'+id,{headers:headers()});if(!r.ok)return;
 const d=await r.json(),a=document.createElement('a');a.href='data:'+d.mime_type+';base64,'+d.content_base64;a.download=d.filename;a.click();
}
async function loadAudit(){
 if(!validAuth())return;
 const r=await fetch('/v1/audit-log?limit=25',{headers:headers()});if(!r.ok)return;
 const items=await r.json(),el=document.getElementById('auditList');el.textContent='';
 if(!items.length){el.textContent='No audit events yet.';return}
 items.forEach(x=>{
  const row=document.createElement('div');row.className='line';
  row.textContent=x.created_at+' · '+x.actor+' · '+x.action+' · '+x.entity_type+(x.entity_id?' · '+x.entity_id:'');
  el.appendChild(row);
 });
}

async function saveCustomer(){
 if(!validAuth()){setStatus('Connect the workspace first.');return}
 const body={name:document.getElementById('customer_name').value.trim(),vat_id:document.getElementById('customer_vat').value.trim()||null};
 const r=await fetch('/v1/customers',{method:'POST',headers:headers(),body:JSON.stringify(body)}),d=await r.json();
 document.getElementById('masterResult').textContent=JSON.stringify(d,null,2);
 if(r.ok){document.getElementById('customer_name').value='';document.getElementById('customer_vat').value='';load()}
}
async function saveProduct(){
 if(!validAuth()){setStatus('Connect the workspace first.');return}
 const body={name:document.getElementById('product_name').value.trim(),unit_price:document.getElementById('product_price').value};
 const r=await fetch('/v1/products',{method:'POST',headers:headers(),body:JSON.stringify(body)}),d=await r.json();
 document.getElementById('masterResult').textContent=JSON.stringify(d,null,2);
 if(r.ok){document.getElementById('product_name').value='';load()}
}
async function saveInvoice(){
 if(!validAuth()){setStatus('Connect the workspace first.');return}
 const opts={headers:headers(),body:JSON.stringify(payload())}, url=currentId?'/v1/invoices/'+currentId:'/v1/invoices', method=currentId?'PUT':'POST';
 const r=await fetch(url,{...opts,method});const data=await r.json();
 document.getElementById('invoiceResult').textContent=JSON.stringify(data,null,2);
 if(r.ok){currentId=data.id;await load();}else setStatus(data.detail?JSON.stringify(data.detail):'Invoice save failed');
}
async function renderInvoice(){
 if(!currentId){setStatus('Save the invoice first.');return}
 const r=await fetch('/v1/invoices/'+currentId+'/render',{method:'POST',headers:headers()}), data=await r.json();
 if(!r.ok){document.getElementById('invoiceResult').textContent=JSON.stringify(data,null,2);return}
 const dl=(b64,name,type)=>{if(!b64)return;const a=document.createElement('a');a.href='data:'+type+';base64,'+b64;a.download=name;a.click()};
 dl(data.ubl_xml_base64,(data.invoice_number||'invoice')+'.xml','application/xml');
 dl(data.cii_xml_base64,(data.invoice_number||'invoice')+'-cii.xml','application/xml');
 if(data.facturx_pdf_base64) dl(data.facturx_pdf_base64,(data.invoice_number||'invoice')+'-facturx.pdf','application/pdf');
 document.getElementById('invoiceResult').textContent='UBL + CII downloaded'+(data.facturx_pdf_base64?' + Factur-X PDF.':'.');
}
document.getElementById('issue_date').value=today();
</script>
</body></html>"""

def dashboard_html() -> HTMLResponse:
    return HTMLResponse(HTML)
