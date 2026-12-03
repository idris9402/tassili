"""Minimal browser UI for the Tassili Cloud MVP."""

from fastapi.responses import HTMLResponse

HTML = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Tassili Cloud</title>
<style>
body{font-family:system-ui,sans-serif;margin:0;background:#f5f7fb;color:#172033}
header{background:#172033;color:white;padding:24px 7%}main{max-width:1100px;margin:28px auto;padding:0 20px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:16px}
.card{background:white;border-radius:14px;padding:22px;box-shadow:0 4px 18px #0000000d}
h1{margin:0 0 6px}.muted{color:#64748b}.value{font-size:30px;font-weight:700}
button{background:#172033;color:white;border:0;border-radius:9px;padding:11px 16px;cursor:pointer}
input,textarea{width:100%;box-sizing:border-box;padding:10px;border:1px solid #d7dce5;border-radius:8px;margin:6px 0 12px}
#status{margin-top:12px}
</style>
</head>
<body>
<header><h1>Tassili Cloud</h1><div>European e-invoicing workspace · EN 16931 · UBL · CII · Factur-X</div></header>
<main>
<section class="grid">
<div class="card"><div class="muted">Invoices</div><div id="invoices" class="value">—</div></div>
<div class="card"><div class="muted">Customers</div><div id="customers" class="value">—</div></div>
<div class="card"><div class="muted">Products</div><div id="products" class="value">—</div></div>
<div class="card"><div class="muted">Validation</div><div class="value">EN 16931</div></div>
</section>
<section class="card" style="margin-top:18px">
<h2>Connect workspace</h2>
<p class="muted">Enter your API key and organization ID to load the current workspace.</p>
<label>API key</label><input id="key" type="password" autocomplete="off">
<label>Organization ID</label><input id="org" autocomplete="off">
<button onclick="load()">Load dashboard</button>
<div id="status" class="muted"></div>
</section>
</main>
<script>
async function load(){
 const key=document.getElementById('key').value.trim(), org=document.getElementById('org').value.trim();
 if(!key||!org){document.getElementById('status').textContent='API key and organization ID are required.';return}
 const headers={'X-API-Key':key,'X-Organization-ID':org};
 try{
  const [i,c,p]=await Promise.all([
   fetch('/v1/invoices',{headers}),fetch('/v1/customers',{headers}),fetch('/v1/products',{headers})
  ]);
  if(!i.ok||!c.ok||!p.ok) throw new Error('API request failed');
  document.getElementById('invoices').textContent=(await i.json()).length;
  document.getElementById('customers').textContent=(await c.json()).length;
  document.getElementById('products').textContent=(await p.json()).length;
  document.getElementById('status').textContent='Workspace loaded.';
 }catch(e){document.getElementById('status').textContent=e.message}
}
</script>
</body></html>"""


def dashboard_html() -> HTMLResponse:
    return HTMLResponse(HTML)
