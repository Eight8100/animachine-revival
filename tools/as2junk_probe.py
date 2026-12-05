"""Run the 0.52 obfuscation junk (state variable "\x01") until the first real instruction. usage: as2junk_probe.py file.swf [Class ...]"""
import sys
sys.path.insert(0, __file__.rsplit('/', 1)[0])
from as2flow import load, decode
def run(code, start=0, maxsteps=20000, verbose=False):
    st=[]; vars={}; q=start; pool=[]; steps=0; path=[]
    def pop():
        return st.pop() if st else None
    while steps<maxsteps:
        steps+=1
        op,size,text,extra=decode(code,q,pool)
        nxt=q+size
        if op==0x96:
            for it in text[5:].split(', '):
                if it.startswith("'"): st.append(eval(it))
                elif it=='True': st.append(True)
                elif it=='False': st.append(False)
                elif it in('undef','null'): st.append(None)
                else:
                    try: st.append(float(it))
                    except: return q,'push?',text,steps
            q=nxt; continue
        if op==0x3C: v=pop(); n=pop(); vars[n]=v; q=nxt; continue
        if op==0x1D: v=pop(); n=pop(); vars[n]=v; q=nxt; continue
        if op==0x1C: n=pop(); st.append(vars.get(n)); q=nxt; continue
        if op==0x0E: b=pop(); a=pop(); st.append(float(a or 0)==float(b or 0)); q=nxt; continue
        if op==0x12: st.append(not pop()); q=nxt; continue
        if op in(0x0A,0x47): b=pop(); a=pop(); st.append(float(a or 0)+float(b or 0)); q=nxt; continue
        if op==0x0B: b=pop(); a=pop(); st.append(float(a or 0)-float(b or 0)); q=nxt; continue
        if op==0x17: pop(); q=nxt; continue
        if op==0x99: q=nxt+extra; continue
        if op==0x9D:
            c=pop(); q = nxt+extra if c else nxt; continue
        return q, op, text, steps, len(st), st[-3:]
    return q,'maxsteps'
if __name__=='__main__':
    blocks=load(sys.argv[1])
    for name in (sys.argv[2:] or sorted(blocks)):
        code=blocks[name][1]
        print(name, run(code))
