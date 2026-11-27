import {chromium} from 'playwright';
import {spawn} from 'node:child_process';
import fs from 'node:fs';
const root='/tmp/pc/paperchat', out='/tmp/real-demo';
fs.mkdirSync(out,{recursive:true});
const backend=spawn(root+'/backend/.venv/bin/python',['-m','uvicorn','app.main:create_app','--factory','--host','127.0.0.1','--port','8000'],{cwd:root+'/backend',env:{...process.env,DATA_DIR:'/tmp/paperchat-real'},stdio:['ignore',fs.openSync('/tmp/api.log','w'),fs.openSync('/tmp/api-err.log','w')]});
const frontend=spawn(process.execPath,[root+'/frontend/node_modules/vite/bin/vite.js','--host','127.0.0.1','--port','5173'],{cwd:root+'/frontend',stdio:'ignore'});
let browser;
const ask=async(page,q,n)=>{
  for(let i=0;i<4;i++){
    await page.getByLabel('Your question').fill(q);await page.getByLabel('Send message').click();
    try{await page.locator('.message.assistant').nth(n).waitFor({timeout:40000});
      const t=await page.locator('.message.assistant').nth(n).innerText(); if(!/did not respond|try again|could not reach/i.test(t)) return t;}catch{}
    await page.waitForTimeout(6000);
  } return 'FAILED';
};
try{
 for(let i=0;i<100;i++){try{if((await fetch('http://127.0.0.1:8000/api/health')).ok&&(await fetch('http://127.0.0.1:5173')).ok)break}catch{}await new Promise(r=>setTimeout(r,200))}
 browser=await chromium.launch({executablePath:'/usr/bin/google-chrome',headless:true,args:['--no-sandbox']});
 const ctx=await browser.newContext({viewport:{width:1365,height:950},recordVideo:{dir:out,size:{width:1365,height:950}}});
 const page=await ctx.newPage(); const errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.goto('http://127.0.0.1:5173'); await page.waitForTimeout(2000);
 await page.screenshot({path:out+'/01-empty.png',fullPage:true});
 await page.locator('input[type=file]').setInputFiles(root+'/demo/team-handbook.pdf');
 await page.locator('.doc strong').waitFor({timeout:60000}); await page.waitForTimeout(1500);
 await page.waitForTimeout(3000);
 console.log('Q1',await ask(page,'What is the annual leave allowance?',0));
 await page.locator('.sources summary').first().click().catch(()=>{});
 await page.screenshot({path:out+'/02-answer-source.png',fullPage:true}); await page.waitForTimeout(5000);
 console.log('Q2',await ask(page,'And when does the office open?',1)); await page.waitForTimeout(4500);
 console.log('Q3',await ask(page,'How long do refunds take?',2)); await page.waitForTimeout(4500);
 console.log('Q4',await ask(page,'What is the CEO birthday?',3));
 await page.screenshot({path:out+'/03-abstain.png',fullPage:true}); await page.waitForTimeout(4500);
 await page.reload(); await page.locator('.message.assistant').nth(3).waitFor({timeout:20000}); await page.waitForTimeout(4000);
 await page.getByRole('button',{name:'General chat',exact:true}).click(); await page.waitForTimeout(1500);
 console.log('GEN',await ask(page,'In one sentence, what is RAG?',0)); await page.waitForTimeout(4500);
 await page.getByRole('button',{name:'Ask documents',exact:true}).click(); await page.waitForTimeout(3500);
 console.log('docs msgs',await page.locator('.message').count());
 await page.setViewportSize({width:390,height:844}); await page.waitForTimeout(800);
 await page.screenshot({path:out+'/04-mobile.png',fullPage:true});
 console.log('overflow',await page.evaluate(()=>document.documentElement.scrollWidth>window.innerWidth),'errors',JSON.stringify(errors));
 await page.close(); await ctx.close(); console.log('VIDEO',await page.video().path());
}finally{if(browser)await browser.close();backend.kill('SIGTERM');frontend.kill('SIGTERM');await new Promise(r=>setTimeout(r,800));}
