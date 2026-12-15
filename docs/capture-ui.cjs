// Real dashboard, synthetic content only. Run with Node + Playwright + Chromium.
const { chromium } = require('playwright');
const http = require('node:http');
const fs = require('node:fs/promises');
const path = require('node:path');
const root=path.resolve(__dirname,'../web');
const out=path.resolve(__dirname,'screenshots');
(async()=>{
 await fs.mkdir(out,{recursive:true});
 const server=http.createServer(async(req,res)=>{
  const name=new URL(req.url,'http://127.0.0.1').pathname;
  const allow={'/':'index.html','/style.css':'style.css','/app.js':'app.js','/direct.js':'direct.js','/icon.svg':'icon.svg','/manifest.webmanifest':'manifest.webmanifest','/sw.js':'sw.js'};
  if(name==='/hls.min.js'){res.writeHead(200,{'Content-Type':'application/javascript'});return res.end('// unused in preview')}
  if(!allow[name]){res.writeHead(404);return res.end()}
  try{const mime={'.html':'text/html','.css':'text/css','.js':'application/javascript','.svg':'image/svg+xml','.webmanifest':'application/manifest+json'};res.writeHead(200,{'Content-Type':mime[path.extname(allow[name])]});res.end(await fs.readFile(path.join(root,allow[name])))}catch{res.writeHead(500);res.end()}
 });
 await new Promise(r=>server.listen(0,'127.0.0.1',r));
 let browser;
 try{
  browser=await chromium.launch({headless:true,executablePath:process.env.CHROME_BIN||undefined,args:['--no-sandbox']});
  for(const [name,width,height] of [['desktop',1600,1000],['mobile',430,932],['landscape',932,430]]){
   const page=await browser.newPage({viewport:{width,height},deviceScaleFactor:1,colorScheme:'dark'});
   await page.route('**/*',route=>route.request().url().startsWith('http://127.0.0.1:')?route.continue():route.abort());
   await page.goto('http://127.0.0.1:'+server.address().port);
   await page.evaluate(()=>{
    document.querySelector('#video').hidden=true;
    const c=document.querySelector('#directCanvas');c.hidden=false;c.width=1920;c.height=1080;
    const x=c.getContext('2d');const sky=x.createLinearGradient(0,0,0,1080);sky.addColorStop(0,'#122c45');sky.addColorStop(.58,'#507f8b');sky.addColorStop(1,'#e1c49b');x.fillStyle=sky;x.fillRect(0,0,1920,1080);
    x.fillStyle='#ffddb0';x.beginPath();x.arc(1490,250,110,0,Math.PI*2);x.fill();
    for(const [color,pts] of [['#496a78',[[0,720],[340,350],[590,590],[1000,225],[1550,720],[1920,390]]],['#273f4a',[[0,840],[480,480],[840,800],[1280,420],[1920,740]]],['#182a34',[[0,930],[410,730],[980,990],[1520,680],[1920,920]]]]){x.fillStyle=color;x.beginPath();x.moveTo(0,1080);for(const [a,b] of pts)x.lineTo(a,b);x.lineTo(1920,1080);x.closePath();x.fill()}
    x.fillStyle='#fff';x.font='600 60px system-ui';x.fillText('DEMO · SHIELD HUB',75,950);x.font='30px system-ui';x.fillText('Synthetic preview / no private media',78,1002);
    document.querySelector('#placeholder').hidden=true;document.querySelector('#status').dataset.state='live';document.querySelector('#statusText').textContent='En directo';document.querySelector('#notice').textContent='Vista de demostración · vídeo sintético';document.querySelector('#audioActual').textContent='AAC · demo';document.querySelector('#stop').disabled=false;
   });
   await page.screenshot({path:path.join(out,name+'.png'),fullPage:name==='mobile'});
   await page.close();
  }
 }finally{if(browser)await browser.close();await new Promise(r=>server.close(r))}
})().catch(e=>{console.error(e);process.exitCode=1});
