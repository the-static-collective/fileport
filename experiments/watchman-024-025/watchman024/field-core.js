/* Small browser embodiment of the count witness comparison; no inference or network. */
(function(root){
'use strict';
function assert(c,m){if(!c)throw Error(m)}
function row(state,value,basis){
 assert(['observed','absent','unknown'].includes(state),'Invalid witness state');
 assert(typeof basis==='string'&&basis.trim().length>0&&basis.length<=200,'Describe the source or why it is unknown.');
 assert(state==='observed'?Number.isInteger(value)&&value>=0&&value<=1000000:value===null,'Enter a nonnegative whole count, or mark it unknown.');
 return {state,value,basis}
}
function judge(a,b,depends){
 a=row(a.state,a.value,a.basis);b=row(b.state,b.value,b.basis);
 assert(Array.isArray(depends)&&depends.length<=12&&depends.every(x=>typeof x==='string'&&x.trim().length>0&&x.length<=120),'Invalid dependent decisions');
 let status=a.state==='unknown'||b.state==='unknown'?'UNKNOWN':a.state===b.state&&a.value===b.value?'UNCHANGED':b.state==='absent'?'ABSENT_AT_CHECK':a.state==='absent'?'NEWLY_OBSERVED':'CHANGED';
 let advisory=status==='UNCHANGED'?'NO_CHANGE':status==='UNKNOWN'?'HOLD_INCOMPLETE_EVIDENCE':depends.length?'RECHECK_DECLARED_DEPENDENTS':'CHANGE_OUTSIDE_DECLARED_DEPENDENCIES';
 return {status,advisory,before:a,after:b,declared_dependents:depends,authority:'none'}
}
let v={row,judge};if(typeof module!=='undefined')module.exports=v;else root.WatchField=v;
})(globalThis);
