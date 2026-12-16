const {chromium} = require('playwright');
const path = require('node:path');
(async () => {
 const browser = await chromium.launch({channel:'chrome', headless:true});
 try {
 const p = await browser.newPage();

 p.on('pageerror', e=>console.error(e.message.slice(0,240)));
 await p.route('**/*', route=>{
   const file = new URL(route.request().url()).pathname;
   if (file === '/') return route.fulfill({contentType:'text/html',body:'<!doctype html><body><div id="edit"></div></body>'});
   return route.fulfill({contentType:'text/javascript',path:path.join(process.argv[2],file.includes('chunk-')?'chunk.js':'ckeditor-BFnyEZut.js')});
 });
 await p.goto('http://localhost/');
 console.log(await p.evaluate(async()=>{
   window.I18n={t:s=>s,locale:'en'};
   window.OpenProject={};
   const {FullEditor}=await import('/editor.js');
   const e=await FullEditor.createCustomized(document.querySelector('#edit'),{toolbar:["legacyUnderline","legacyMark","legacy-color","legacy-font-size","opShowSource"],openProject:{context:{macros:false},pluginContext:{services:{currentUser:{userId:1}}}},root:{initialData:''}});
   const sample='**bold** <span style="color:#212121;font-size:10.0pt;background-color:rgb(255,255,255);">text</span> <u>line</u> <mark class="marker-blue">blue</mark>\n\n- [x] done\n- [ ] pending\n\n<table><tbody><tr><td><ul class="todo-list"><li><label class="todo-list__label"><input type="checkbox" checked="checked" disabled="disabled"><span class="todo-list__label__description">check</span></label></li></ul></td></tr></tbody></table>';
   e.setData(sample);
   if(e.getData({trim:'none'})!==sample) throw Error('original changed');
   e.model.change(writer=>writer.insertText('Edited ', e.model.document.getRoot().getChild(0),0));
   const a=e.getData();
   e.setData(a);
   const b=e.getData();
   if (a!==b || !['Edited','**bold**','color:#212121','font-size:10.0pt','background-color:rgb','<u>line</u>','marker-blue','[x] done','[ ] pending','checked="checked"','<table'].every(v=>b.includes(v))) throw Error('round trip');
   e.setData('abc');
   e.model.change(w=>w.setSelection(e.model.document.getRoot().getChild(0),'in'));
   e.ui.componentFactory.create('legacyUnderline').fire('execute');
   if(e.getData()!=='<u>abc</u>') throw Error('toolbar');
   const complex = '<span style="color:#112233;"><strong>A <u><span style="font-size:11pt;">nested</span></u></strong></span>\n\n<macro class="toc"></macro>\n\n<macro class="child_pages" data-page="Example" data-include-parent="true"></macro>\n\n<macro class="custom" data-macro-name="sample"></macro>';
   function change() {
     e.model.change(w=>{
       const para=w.createElement('paragraph');
       w.append(para,e.model.document.getRoot());
       w.insertText('Edited',para,0);
     });
     const out=e.getData();
     e.setData(out);
     return e.getData();
   }
   e.setData(complex);
   const saved = change();
   const twice = change();
   for (const value of [saved,twice]) {
     if (!['#112233','11pt','<u>nested</u>','**','class="toc"','class="child_pages"','data-page="Example"','data-include-parent="true"','data-macro-name="sample"'].every(part => value.includes(part))) throw Error('nested formatting or macro lost');
   }
   e.setData('<table><tbody><tr><td colspan="2"><ul><li><a href="https://example.org"><u>Link</u></a></li></ul></td></tr><tr><td>1</td><td>2</td></tr></tbody></table>');
   const table=change();
   if(!['colspan="2"','<ul','<li','<a ','<u>','Link'].every(part=>table.includes(part))) throw Error('nested table');
   e.setData('');
   e.editing.view.focus();
   const transfer = new DataTransfer();
   transfer.setData('text/html','<html xmlns:o="urn:schemas-microsoft-com:office:office"><body><p class="MsoNormal" style="color:#123456;font-size:12pt;mso-line-height-rule:exactly"><b>Word</b> <u>line</u></p><table><tr><td style="color:#125678;font-size:14pt">Excel</td></tr></table></body></html>');
   transfer.setData('text/plain','Word line Excel');
   e.ui.getEditableElement().dispatchEvent(new ClipboardEvent('paste',{clipboardData:transfer,bubbles:true,cancelable:true}));
   await new Promise(resolve=>setTimeout(resolve,100));
   const pasted=change();
   for (const value of [pasted,change()]) {
     if(!['12pt','14pt','rgb(18, 52, 86)','rgb(18, 86, 120)','**Word**','<u>line</u>','<table','Excel'].every(part=>value.includes(part)) || /mso-|MsoNormal/.test(value)) throw Error('Office paste');
   }
   return 'mixed HTML + Markdown, table, tasks, edit, reopen toolbar, nested formatting, macros and Office paste OK';
 }));
 } finally {await browser.close()}
})().catch(err=>{console.error(err.stack.slice(0,650));process.exitCode=1});
