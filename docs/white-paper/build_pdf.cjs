// Imprime el white paper con Chromium por CDP. Uso:
// BROWSER_BIN=<Chromium> node docs/white-paper/build_pdf.cjs
const {spawn} = require("node:child_process");
const {mkdtempSync, writeFileSync} = require("node:fs");
const {pathToFileURL} = require("node:url");
const path = require("node:path");

const browser = process.env.BROWSER_BIN;
if (!browser) { console.error("BROWSER_BIN requerido"); process.exit(2); }
const htmlPath = path.resolve(__dirname, "AudioSense-White-Paper-ES.html");
const pdfPath = path.resolve(__dirname, "..", "..", "AudioSense-White-Paper-ES.pdf");
const profile = mkdtempSync(path.join(require("node:os").tmpdir(), "audiosense-print-"));

const proc = spawn(browser, [
  "--headless=new", "--no-first-run", "--no-default-browser-check",
  "--disable-background-networking", "--disable-sync", "--disable-extensions",
  "--remote-debugging-pipe", "--user-data-dir=" + profile,
  "--window-size=1440,1200", "about:blank",
], {stdio: ["ignore", "ignore", "ignore", "pipe", "pipe"]});

let next = 0, buf = "", sessionId;
const calls = new Map();
proc.stdio[4].setEncoding("utf8").on("data", (chunk) => {
  const frames = (buf + chunk).split("\0");
  buf = frames.pop();
  for (const frame of frames) {
    const msg = JSON.parse(frame);
    if (calls.has(msg.id)) { calls.get(msg.id)(msg); calls.delete(msg.id); }
  }
});

function call(method, params = {}) {
  const id = ++next;
  return new Promise((resolve, reject) => {
    calls.set(id, (msg) => msg.error ? reject(Error(method + ": " + JSON.stringify(msg.error))) : resolve(msg.result));
    proc.stdio[3].write(JSON.stringify({id, method, params, sessionId}) + "\0");
  });
}

function evaluate(expression) {
  return call("Runtime.evaluate", {expression, returnByValue: true, awaitPromise: true})
    .then((r) => { if (r.exceptionDetails) throw Error("js"); return r.result.value; });
}

(async () => {
  const timer = setTimeout(() => { try { proc.kill(); } catch (_) {} process.exit(3); }, 180000);
  const {targetId} = await call("Target.createTarget", {url: "about:blank"});
  sessionId = (await call("Target.attachToTarget", {targetId, flatten: true})).sessionId;
  await call("Page.enable");
  await call("Page.navigate", {url: pathToFileURL(htmlPath).href});
  await call("Emulation.setEmulatedMedia", {media:"print"});
  await new Promise((r) => setTimeout(r, 800));
  await evaluate("document.fonts.ready.then(() => true)");
  const layout = await evaluate(`[...document.querySelectorAll('.sheet')].map((s,i)=>{
    const box=s.getBoundingClientRect(), m=s.querySelector('main').getBoundingClientRect();
    const right=Math.max(...[...s.querySelectorAll('table,svg,div,p,td,th')].map(el=>el.getBoundingClientRect().right));
    return [i+1, Math.round((s.querySelector('footer').getBoundingClientRect().top-m.bottom)/3.78), Math.round((box.right-right)/3.78)];
  })`);
  if(process.argv.includes("--layout")) console.log(layout.map(([n,b,r])=>n+"="+b+"/"+r).join(" "));
  if (!layout.length || layout.length > 35 || layout.some(([n,b,r])=> b<3 || r<14))
    throw Error("Revisar composición " + JSON.stringify(layout.filter(([n,b,r])=> b<3 || r<14)));
  const references = await evaluate(`Array.from(document.links, a => a.href)`);
  if (references.some(href => !href.startsWith("https://"))) throw Error("Enlace no público");
  const {data} = await call("Page.printToPDF", {
    landscape: false, displayHeaderFooter: false, printBackground: true, scale: 1,
    marginTop: 0, marginBottom: 0, marginLeft: 0, marginRight: 0, preferCSSPageSize: true,
  });
  const pdf = Buffer.from(data, "base64");
  // El diccionario editorial sustituye los metadatos automáticos sin mover la tabla de referencias.
  const start = pdf.indexOf("/Creator (");
  const end = pdf.indexOf(">>", start);
  const fields = "/Creator (makeAutomatic)\n/Author (makeAutomatic)\n/Subject (AudioSense by makeAutomatic - White paper 1.0.0)\n/Producer (makeAutomatic)\n";
  if (start < 0 || end > pdf.indexOf("endobj") || end - start < fields.length)
    throw Error("Revisar metadatos del PDF");
  pdf.write(fields.padEnd(end - start), start, "ascii");
  const raw = pdf.toString("latin1");
  if (/file:\/\/|\/Launch\b|\/EmbeddedFile|\/Metadata\b|Mozilla|HeadlessChrome/i.test(raw))
    throw Error("Revisar datos externos del PDF");
  if ((raw.match(/\/Type\s*\/Page\b/g)||[]).length !== layout.length)
    throw Error("Paginación inesperada");
  const targets = [...raw.matchAll(/\/URI\s*\(([^\r\n]*?)\)\s*>>/g)]
    .map(match => match[1].replace(/\\([()])/g, "$1"));
  if (targets.some(href => !references.includes(href)) ||
      references.some(href => !targets.includes(href))) throw Error("Revisar enlaces del PDF");
  writeFileSync(pdfPath, pdf);
  writeFileSync(path.join(__dirname, path.basename(pdfPath)), pdf);
  clearTimeout(timer);
  console.log(JSON.stringify({pages: layout.length, bytes: pdf.length}));
  proc.kill();
  process.exit(0);
})().catch((err) => { console.error(err.message); try { proc.kill(); } catch (_) {} process.exit(1); });
