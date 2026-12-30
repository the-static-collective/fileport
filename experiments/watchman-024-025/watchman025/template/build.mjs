import {readFileSync,writeFileSync} from 'node:fs';
const names=['bridge.cjs','living-lexicon.js','TEACHME.json','USEME.md'];
const files=Object.fromEntries(names.map(n=>[n,readFileSync(n).toString('base64')]));
writeFileSync('INSTRUMENT.json',JSON.stringify({schema:'watchman.checked-relief/v1',app:'fileport-duplicate-relief',files})+'\n');
