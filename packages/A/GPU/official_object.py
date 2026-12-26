"""Only pipe stdout straight into the authorized transfer over a private channel. Never save links."""
from packages.A.GPU import weights as w
import sys,json,urllib.request as u,urllib.parse as p
class Link(u.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        a=p.urlsplit(newurl)
        if a.scheme!='https' or a.netloc!='us.aws.cdn.hf.co' or not self.row['sha256'] or headers.get('X-Repo-Commit')!=self.row['revision'] or headers.get('X-Linked-Etag','').strip('"')!=self.row['sha256'] or int(headers.get('X-Linked-Size','0'))!=self.row['bytes']:
            print('metadata mismatch',file=sys.stderr)
            raise SystemExit(1)
        self.link=newurl
        return None
def get(idx):
    rows=w.files()
    w.require(type(idx) is int and 0<=idx<len(rows) and rows[idx]['sha256'],'weight index')
    row=rows[idx]
    bridge=Link();bridge.row=row
    url=w.HUB+row['repo']+'/resolve/'+row['revision']+'/'+row['path']
    try: u.build_opener(bridge).open(u.Request(url,method='HEAD'),timeout=20)
    except u.HTTPError as e:
        if e.code not in (302,307):raise ValueError('status')
    return {'idx':idx,'url':bridge.link}
if __name__=='__main__':
    try:
        w.require(not sys.stdout.isatty() and w.remote(w.files())==3,'metadata or output')
        print(json.dumps([get(i) for i in map(int,sys.argv[1:])]))
    except Exception as e:
        print(type(e).__name__,file=sys.stderr)
        sys.exit(2)
