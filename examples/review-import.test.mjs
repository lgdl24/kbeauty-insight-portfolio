import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
const require=createRequire(import.meta.url);
const api=require('./review-import.js');
const header='market,channel,product,review_date,text,rating,label,prediction';
const good='US,TEST,Test,2025-01-01,"Great, lightweight",5,positive,positive';
const data=()=>api.parse(header+'\n'+good,'test.csv');
test('CSV quoted commas, BOM and actual labeled comparison',()=>{
 const p=api.parse('\ufeff'+header+'\r\n'+good+'\r\n'+good,'test.csv');
 assert.equal(p.rows.length,1);assert.equal(p.duplicates,1);assert.equal(p.rows[0].text,'Great, lightweight');
 const s=api.summarize(p.rows,p.duplicates);assert.equal(s.evaluation.n,1);assert.equal(s.evaluation.accuracy,1);assert.equal(s.provided.accuracy,1);
});
test('No human label means no accuracy; no data persistence in result',()=>{
 const r={...data().rows[0],label:null,prediction:null};const s=api.summarize([r]);
 assert.equal(s.evaluation.accuracy,null);assert(!JSON.stringify(s).includes(r.text));
});
test('Invalid date and disallowed columns rejected',()=>{
 assert.throws(()=>api.parse(header+'\n'+good.replace('2025-01-01','2025-02-31'),'a.csv'));
 assert.throws(()=>api.parse(header+',email\n'+good+',x@example.com','a.csv'));
 assert.throws(()=>api.validate([{...data().rows[0],text:'good, contact me at hidden@example.com'}]));
});
test('JSON and escaped quotes are supported',()=>{
 const p=api.parse(JSON.stringify([{...data().rows[0],text:'Good "gel"'}]),'a.json');assert.equal(p.rows[0].text,'Good "gel"');
 assert.equal(api.parse(header+'\n'+good.replace('Great, lightweight','Great ""gel""'),'a.csv').rows[0].text,'Great "gel"');
});
