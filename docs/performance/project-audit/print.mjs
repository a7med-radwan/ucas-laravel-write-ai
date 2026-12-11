import {spawn} from 'node:child_process';
import {mkdtemp, readFile, writeFile} from 'node:fs/promises';
import {once} from 'node:events';
import {setTimeout as sleep} from 'node:timers/promises';
const [html, output] = process.argv.slice(2);
const profile=await mkdtemp('/tmp/write-ai-report-chromium-');
const browser=spawn('chromium',['--no-sandbox','--headless','--disable-dev-shm-usage','--disable-background-networking','--disable-gpu','--remote-debugging-port=0','--user-data-dir='+profile,'about:blank'],{stdio:'ignore',env:{...process.env,XDG_CACHE_HOME:'/tmp'}});
let ws;
try {
    let port;
    for (let i=0; i<100 && !port; i++) {
        try {port=(await readFile(profile+'/DevToolsActivePort','utf8')).split('\n')[0];}
        catch(e) {if(e.code!=='ENOENT') throw e; await sleep(50);}
    }
    if (!port) throw Error('Chromium did not start');
    const [page]=await (await fetch('http://127.0.0.1:'+port+'/json/list')).json();
    ws=new WebSocket(page.webSocketDebuggerUrl);
    await once(ws,'open');
    const pending=new Map();
    let serial=0;
    ws.addEventListener('message',({data})=>{
        const item=JSON.parse(data);
        if(pending.has(item.id)){
            const [resolve,reject]=pending.get(item.id);
            pending.delete(item.id);
            if(item.error) reject(new Error(item.error.message)); else resolve(item.result);
        }
    });
    function send(method,params={}){
        return new Promise((resolve,reject)=>{
            const id=++serial;
            pending.set(id,[resolve,reject]);
            ws.send(JSON.stringify({id,method,params}));
        });
    }
    await send('Page.enable');
    const {frameTree}=await send('Page.getFrameTree');
    await send('Page.setDocumentContent',{frameId:frameTree.frame.id,html:await readFile(html,'utf8')});
    const state=await send('Runtime.evaluate',{expression:'document.fonts.ready.then(() => [document.dir, document.querySelectorAll("section.page").length, document.fonts.check(\'11pt "Noto Sans Arabic"\', "العربية")])',awaitPromise:true,returnByValue:true});
    if (state.result.value?.[0] !== 'rtl' || state.result.value?.[1] !== 3) throw new Error('Report markup did not load');
    console.log(JSON.stringify(state.result.value));
    const result=await send('Page.printToPDF',{printBackground:true,preferCSSPageSize:true});
    await writeFile(output,Buffer.from(result.data,'base64'));
} finally {
    ws?.close();
    browser.kill();
}
