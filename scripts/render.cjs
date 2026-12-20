/* node render.cjs preview.html new.mp4 [action] [maxFrames] */
const fs=require('fs'),cp=require('child_process'),http=require('http'),crypto=require('crypto')
const [input,output,action,limit]=process.argv.slice(2)
if(!output||fs.existsSync(output))throw Error('Specify an input player and a fresh output path')
const chrome=process.env.CHROME||'C:/Program Files/Google/Chrome/Application/chrome.exe'
const key='/'+crypto.randomBytes(18).toString('hex')
const render=async function(){
 ready=true
 let screen=document.createElement('canvas');screen.width=1920;screen.height=1440
 let g=screen.getContext('2d'),count=0
 async function post(path,body){if(!(await fetch(location.pathname+'/'+path,{method:'POST',body})).ok)throw Error('Output failure')}
 for(let name of names){
  if(ACTION&&ACTION!==name)continue
  $('act').value=name;setup(false)
  for(n=0;n<frames.length;n++){
   draw()
   g.fillStyle='#22344d';g.fillRect(0,0,1920,1440)
   g.drawImage(ctx.canvas,0,0,1980,1542,36,0,1848,1440)
   await post('frame',await new Promise(r=>screen.toBlob(r,'image/jpeg',.97)))
   if(++count>=LIMIT)break
  }
  if(count>=LIMIT)break
 }
 await post('done',String(count))
}
let page=fs.readFileSync(input,'utf8')
let fps=Number(page.match(/"fps":\s*([.0-9]+)/)?.[1])
if(!fps||!page.includes('ready=true;'))throw Error('Use the player from skin.py')
page=page.replace(/ready=true;[\s\S]*?<\/script>/,()=>`const ACTION=${JSON.stringify(action||'').replaceAll('<','\\u003c')},LIMIT=${Number(limit)||Infinity};return (${render})()}).catch(e=>fetch(location.pathname+'/done',{method:'POST',body:'0'}))</script>`)
const profile=fs.mkdtempSync(require('path').resolve('chrome-render-'))
let browser,frames=0,finished=false
let enc=cp.spawn('ffmpeg',['-loglevel','error','-n','-f','image2pipe','-framerate',String(fps),'-vcodec','mjpeg','-i','-','-pix_fmt','yuv420p','-c:v','libx264','-preset','veryfast','-crf','16','-movflags','faststart',output],{stdio:['pipe','ignore','inherit']})
let server=http.createServer((req,res)=>{
 if(req.url===key&&req.method==='GET'){res.setHeader('Content-Type','text/html;charset=utf-8');return res.end(page)}
 if(![key+'/frame',key+'/done'].includes(req.url)||req.method!=='POST'){res.writeHead(404);return res.end()}
 let a=[];req.on('data',b=>a.push(b));req.on('end',()=>{
 let b=Buffer.concat(a)
 if(req.url.endsWith('/done')){finished=frames>0&&frames===Number(b.toString());res.end();enc.stdin.end();return}
 frames++;enc.stdin.write(b,()=>res.end())
 })
})
function stop(){server.close();server.closeAllConnections();browser?.kill();clearTimeout(timer)}
const timer=setTimeout(()=>{enc.kill();stop()},1800000)
enc.on('exit',code=>{stop();console.log(frames,'frames',fps,'fps');process.exitCode=code||!finished?1:0})
enc.stdin.on('error',()=>stop())
server.listen(0,'127.0.0.1',()=>{
 browser=cp.spawn(chrome,['--headless','--disable-gpu','--no-first-run','--user-data-dir='+profile,'http://127.0.0.1:'+server.address().port+key],{windowsHide:true})
 browser.on('exit',()=>{if(!finished)enc.stdin.end()})
})

