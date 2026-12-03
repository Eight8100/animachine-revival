"""Minimal AS2 (SWF DoInitAction/DoAction) disassembler. usage: as2dis.py file.swf outdir"""
import sys,zlib,struct,os
b=open(sys.argv[1],'rb').read(); d=b[:8]+zlib.decompress(b[8:]) if b[:1]==b'C' else b
out=sys.argv[2]; os.makedirs(out,exist_ok=True)
nb=d[8]>>3; p=8+(5+4*nb+7)//8+4
exports={}; inits=[]; acts=[]
def walk(p,end,owner):
  while p<end:
    h=struct.unpack('<H',d[p:p+2])[0]; t=h>>6; l=h&63; p+=2
    if l==63: l=struct.unpack('<I',d[p:p+4])[0]; p+=4
    if t==56:
      n=struct.unpack('<H',d[p:p+2])[0]; q=p+2
      for i in range(n):
        cid=struct.unpack('<H',d[q:q+2])[0]; q+=2; e=d.index(b'\0',q); exports[cid]=d[q:e].decode('latin1'); q=e+1
    if t==59: inits.append((struct.unpack('<H',d[p:p+2])[0],d[p+2:p+l]))
    if t==12: acts.append((owner,d[p:p+l]))
    if t==39: walk(p+4,p+l,struct.unpack('<H',d[p:p+2])[0])
    if t==0: return
    p+=l
walk(p,len(d),0)
N={0x04:'next',0x06:'play',0x07:'stop',0x0A:'add',0x0B:'sub',0x0C:'mul',0x0D:'div',0x10:'and',0x11:'or',0x12:'not',0x17:'pop',0x18:'toInt',0x1C:'getVar',0x1D:'setVar',0x20:'setTarget2',0x21:'strAdd',0x22:'getProp',0x23:'setProp',0x26:'trace',0x34:'getTime',0x3A:'delete',0x3B:'delete2',0x3C:'defLocal',0x3D:'callFunc',0x3E:'return',0x3F:'mod',0x40:'new',0x41:'defLocal2',0x42:'initArray',0x43:'initObject',0x44:'typeof',0x46:'enumerate',0x47:'add2',0x48:'lt2',0x49:'eq2',0x4A:'toNumber',0x4B:'toString',0x4C:'dup',0x4D:'swap',0x4E:'getMember',0x4F:'setMember',0x50:'incr',0x51:'decr',0x52:'callMethod',0x53:'newMethod',0x54:'instanceOf',0x55:'enumerate2',0x60:'bitAnd',0x61:'bitOr',0x62:'bitXor',0x63:'shl',0x64:'shr',0x65:'ushr',0x66:'strictEq',0x67:'gt2',0x68:'strGt',0x69:'extends',0x2B:'castOp',0x2C:'implements',0x2A:'throw',0x9F:'gotoFrame2',0x81:'gotoFrame',0x83:'getURL',0x8B:'setTarget',0x8C:'gotoLabel',0x9A:'getURL2',0x9D:'if',0x99:'jump',0x87:'storeReg',0x88:'constants',0x96:'push',0x8E:'function2',0x9B:'function',0x94:'with',0x8F:'try'}
def cstr(buf,q):
  e=buf.index(b'\0',q); return buf[q:e].decode('latin1'),e+1
def dis(code,f,pool,ind=''):
  q=0
  while q<len(code):
    op=code[q]; q+=1
    if op==0: f.write(ind+'end\n'); continue
    L=0
    if op>=0x80: L=struct.unpack('<H',code[q:q+2])[0]; q+=2
    a=code[q:q+L]; name=N.get(op,hex(op)); s=''
    if op==0x88:
      n=struct.unpack('<H',a[:2])[0]; r=2; pool[:]=[]
      for i in range(n): x,r=cstr(a,r); pool.append(x)
      s=f'[{n}]'
    elif op==0x96:
      r=0; items=[]
      while r<L:
        t=a[r]; r+=1
        if t==0: x,r=cstr(a,r); items.append(repr(x))
        elif t==1: items.append(str(struct.unpack('<f',a[r:r+4])[0])); r+=4
        elif t==2: items.append('null')
        elif t==3: items.append('undef')
        elif t==4: items.append(f'r{a[r]}'); r+=1
        elif t==5: items.append(str(bool(a[r]))); r+=1
        elif t==6: v=a[r+4:r+8]+a[r:r+4]; items.append(repr(struct.unpack('<d',v)[0])); r+=8
        elif t==7: items.append(str(struct.unpack('<i',a[r:r+4])[0])); r+=4
        elif t==8: items.append(repr(pool[a[r]]) if a[r]<len(pool) else f'c{a[r]}'); r+=1
        elif t==9: i=struct.unpack('<H',a[r:r+2])[0]; items.append(repr(pool[i]) if i<len(pool) else f'c{i}'); r+=2
      s=', '.join(items)
    elif op in (0x9D,0x99): s=str(struct.unpack('<h',a)[0])
    elif op==0x87: s=f'r{a[0]}'
    elif op==0x83: x,r=cstr(a,0); y,r=cstr(a,r); s=f'{x!r} {y!r}'
    elif op in (0x8E,0x9B):
      fn,r=cstr(a,0); np_=struct.unpack('<H',a[r:r+2])[0]; r+=2; params=[]
      if op==0x8E:
        r+=3
        for i in range(np_): reg=a[r]; x,r=cstr(a,r+1); params.append(f'{x}@r{reg}' if reg else x)
      else:
        for i in range(np_): x,r=cstr(a,r); params.append(x)
      cs=struct.unpack('<H',a[r:r+2])[0]
      f.write(f'{ind}function {fn}({", ".join(params)}) {{\n'); q+=L
      dis(code[q:q+cs],f,pool,ind+'  '); f.write(ind+'}\n'); q+=cs; continue
    f.write(f'{ind}{name} {s}\n'); q+=L
for cid,code in inits:
  nm=exports.get(cid,f'sprite{cid}')
  with open(os.path.join(out,nm.replace('__Packages.','')+'.asm'),'w') as f: dis(code,f,[])
with open(os.path.join(out,'_frame_actions.asm'),'w') as f:
  for owner,code in acts: f.write(f'## owner {owner} {exports.get(owner,"")}\n'); dis(code,f,[])
print(len(inits),'init blocks',len(acts),'frame blocks')
