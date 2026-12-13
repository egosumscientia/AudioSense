// CDP sobre tuberías privadas, perfil efímero, sin registrar datos del navegador.
const {spawn}=require("node:child_process");
const {createInterface}=require("node:readline");
const {once}=require("node:events");
const env=process.env;
const proc=spawn(env.BROWSER_BIN,["--headless=new","--no-first-run","--no-default-browser-check",
  "--disable-background-networking","--disable-sync","--disable-extensions","--remote-debugging-pipe",
  "--user-data-dir="+env.WORK+"/profile","--window-size=1440,1200","about:blank"],
  {stdio:["ignore","ignore","ignore","pipe","pipe"]});
let next=0, buf="", sessionId, phase="browser";
const calls=new Map();
proc.stdio[4].setEncoding("utf8").on("data", chunk=>{
  const frames=(buf+chunk).split("\0");buf=frames.pop();
  for(const frame of frames){
    const msg=JSON.parse(frame);
    if(calls.has(msg.id)){calls.get(msg.id)(msg);calls.delete(msg.id)}
  }
});
function call(method, params={}){
  const id=++next;
  return new Promise((resolve,reject)=>{
    calls.set(id,msg=>msg.error?reject(Error(method)):resolve(msg.result));
    proc.stdio[3].write(JSON.stringify({id,method,params,sessionId})+"\0");
  });
}
async function evaluate(expression){
  const r=await call("Runtime.evaluate",{expression,returnByValue:true,awaitPromise:true});
  if(r.exceptionDetails)throw Error("js");
  return r.result.value;
}
async function until(label, expression, ms=20000){
  phase=label;
  const end=Date.now()+ms;
  while(Date.now()<end){
    if(await evaluate(expression))return;
    await new Promise(r=>setTimeout(r,250));
  }
  throw Error(label);
}
const text="document.body.innerText";
const button=label=>'[...document.querySelectorAll("button")].find(b=>b.innerText.trim()==='+JSON.stringify(label)+')';
const input=createInterface({input:process.stdin});
const timer=setTimeout(()=>{proc.kill();process.exit(2)},90000);
(async()=>{
  const {targetId}=await call("Target.createTarget",{url:"about:blank"});
  sessionId=(await call("Target.attachToTarget",{targetId,flatten:true})).sessionId;
  await call("Page.navigate",{url:env.AUDIOSENSE_CORS_ORIGINS});
  await until("login",'document.querySelector("input[type=password]")!==null');
  await evaluate('new Promise(r=>setTimeout(r,650))');
  const credentials=JSON.stringify([env.AUDIOSENSE_BOOTSTRAP_ADMIN_USERNAME, env.AUDIOSENSE_BOOTSTRAP_ADMIN_PASSWORD]);
  await evaluate('document.querySelectorAll("form input").forEach((el,i)=>{Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,"value").set.call(el,'+credentials+'[i]);el.dispatchEvent(new Event("input",{bubbles:true}))})');
  await evaluate('document.querySelector("form button").click()');
  const chart='document.querySelectorAll("figure svg.recharts-surface").length>=2';
  await until("before",text+'.includes("-9,03") && '+text+'.includes("1000,00") && '+chart);
  const nav=await evaluate("performance.timeOrigin");
  console.log("before");
  const [data]=await once(input,"line");
  const {id,report}=JSON.parse(data);
  await until("refresh",text+'.includes("-15,05") && '+text+'.includes("2000,00") && '+text+'.includes("'+id+'") && performance.timeOrigin==='+nav+' && '+chart,35000);
  await evaluate(button("Informes")+".click()");
  await until("automatic",button(report)+"!=null");
  await evaluate(button(report)+".click()");
  await until("mean",text+'.includes("-15,0515")');
  await evaluate(button("Generar informe")+".click()");
  await until("manual",text+'.includes("-12,0412")');
  console.log("after");
})().catch(()=>{console.log("FAILED "+phase);process.exitCode=1}).finally(()=>{
  clearTimeout(timer);input.close();proc.kill();
});
