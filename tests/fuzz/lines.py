"""Cut-up and spliced lines: whatever is typed, the sheet must be read without a crash. A seed, then a time in seconds."""
import sys, random, time, collections, signal; sys.path[:0]=['tests','.']
import reviews, reviewed
from cases import CASES
from sycamore.codegen import compile_sheet, lex
seed,secs=int(sys.argv[1]),float(sys.argv[2]); R=random.Random(seed); T=time.time()
LINES=sorted({l for d in (CASES,reviewed.CASES,dict(reviews.SHEETS)) for rows in d.values() for l,_ in rows})
BITS=[':=','=','\\in',',',';','\\sim','(',')','{','}','[',']','^','_','\\frac{','\\placeholder{}','\\mathbf{','|','\\sum_{i=1}^{n}','\\nabla','\\left(','\\right)',"'",'\\leq',' ','\\','\\begin{pmatrix}','&','\\\\','-','x_i','\\hat{']
def line():
    l=R.choice(LINES); k=R.random()
    if k<.3: a=R.randrange(len(l)+1); return l[:a]
    if k<.5: a=R.randrange(len(l)+1); return l[a:]
    if k<.7: a,b=sorted(R.randrange(len(l)+1) for _ in 'ab'); return l[:a]+R.choice(BITS)+l[b:]
    if k<.85: m=R.choice(LINES); return l[:R.randrange(len(l)+1)]+m[R.randrange(len(m)+1):]
    if k<.95: return ''.join(R.choice(BITS) for _ in range(R.randrange(1,6)))
    return l
n=0; seen=collections.Counter(); kinds=collections.Counter()
def late(*_): raise TimeoutError('more than 5 seconds')
signal.signal(signal.SIGALRM,late)
while time.time()-T<secs:
    ls=[line() for _ in range(6)]; n+=6; t=time.time(); signal.alarm(5)
    try: out=compile_sheet([dict(id=f'c{i}',latex=l) for i,l in enumerate(ls)],lambda i:'eq_'+i.replace('.','_'))
    except Exception as e:
        k=type(e).__name__+' '+str(e)[:60]; seen['CRASH '+k]+=1
        if seen['CRASH '+k]<3: print('CRASH',k,ls)
        continue
    finally: signal.alarm(0)
    if time.time()-t>2: seen['slow']+=1; print('SLOW',round(time.time()-t,1),ls)
    for l,c in zip(ls,out):
        for r in c['parts']:
            kinds['error' if 'error' in r else 'read']+=1
            if 'mistake in Sycamore' in r.get('error',''):
                k=r['error'].split('(')[1][:50]; seen['line: '+k]+=1
                if seen['line: '+k]<2: print('LINE',k,repr(l))
print(seed,n,'lines,',dict(kinds),dict(seen)); sys.exit(any(k.startswith('CRASH') for k in seen))
