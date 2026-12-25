"""The parts of the check-up that are the same on a Mac and on Linux."""
import os
import time
import files


def weigh(place,until):
    """(bytes, finished) below a folder."""
    total,waiting = 0,[place]
    while waiting:
        if time.monotonic()>until:
            return total,False
        try:
            for e in os.scandir(waiting.pop()):
                info = e.stat(follow_symlinks=False)
                if e.is_dir(follow_symlinks=False):
                    waiting.append(e.path)
                else:
                    total += info.st_blocks*512         # what it really takes, so files kept only online count as nothing
        except OSError:
            continue
    return total,True


def busy(first,now,seconds):
    span = max(.01,seconds)*(os.cpu_count() or 1)
    most = sorted(((max(0,v[1]-first[n][1])/span*100,n) for n,v in now.items() if n in first),reverse=True)
    return ["Using the processor most now: "+", ".join(f"{n} {x:.0f}%" for x,n in most[:6] if x>=1 or n==most[0][1]),
            "Using the most memory: "+", ".join(f"{n} {v[0]/1e9:.1f} GB" for n,v in sorted(now.items(),key=lambda i:-i[1][0])[:8])]


def folders(temp):
    until = time.monotonic()+4
    size,whole = weigh(temp,min(until,time.monotonic()+1.2))
    out = [f"Temporary files: {'' if whole else 'over '}{size/1e9:.1f} GB"]
    big = []
    for name in files.FOLDERS:
        found = list(files.pick(files.known(name),deep=True,most=30000,until=until))
        out.append(f"{name}: {sum(f[1] for f in found)/1e9:.1f} GB in files"+(" so far" if time.monotonic()>until else ""))
        big += found
    big.sort(key=lambda f:-f[1])
    return [*out,"Biggest files:\n"+"\n".join(f"  {f[1]/1e9:.2f} GB  {time.strftime('%Y-%m-%d',time.localtime(f[2]))}  {f[0]}" for f in big[:12] if f[1]>5e7)]
