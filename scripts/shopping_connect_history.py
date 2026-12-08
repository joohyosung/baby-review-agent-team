"""Shopping Connect exclusion ledger. Two business columns; no affiliate URLs.
No browser/network access. Missing DB/schema fails closed. Does not retire or
replace the separate material-store gate. Import audit belongs in reports.
"""
import argparse
import json
import re
from urllib.parse import urlsplit

TABLE='shopping_connect_history'

def identity(url):
    if not isinstance(url,str):raise ValueError('product info URL required')
    p=urlsplit(url)
    if (p.scheme!='https' or p.netloc not in ('smartstore.naver.com','m.smartstore.naver.com','brand.naver.com') or '?' in url or '#' in url or not re.fullmatch(r'/[A-Za-z0-9_-]+/products/[0-9]+',p.path)):
        raise ValueError('actual Naver product info URL required; internal/affiliate URLs refused')
    return p.path.rsplit('/',1)[1]

def initialize(conn):
    conn.execute('CREATE TABLE IF NOT EXISTS shopping_connect_history (product_name text NOT NULL CHECK (length(btrim(product_name))>0), product_info_url text NOT NULL, PRIMARY KEY(product_name,product_info_url))')

def remember(conn,product_name,product_info_url):
    identity(product_info_url)
    if not isinstance(product_name,str) or not product_name.strip():raise ValueError('product name required')
    conn.execute('INSERT INTO shopping_connect_history(product_name,product_info_url) VALUES (%s,%s) ON CONFLICT DO NOTHING',(product_name,product_info_url))
    if not conn.execute('SELECT 1 FROM shopping_connect_history WHERE product_name=%s AND product_info_url=%s',(product_name,product_info_url)).fetchone():raise ValueError('history readback failed')

def rows(conn):
    return [dict(zip(('product_name','product_info_url'),r)) for r in conn.execute('SELECT product_name,product_info_url FROM shopping_connect_history ORDER BY product_name,product_info_url')]

def duplicate(conn,product_name,product_info_url):
    product_id=identity(product_info_url)
    return any(r['product_name']==product_name or identity(r['product_info_url'])==product_id for r in rows(conn))

def record_writing(conn,request,collection):
    """Call only after the existing material-store exact readback gate."""
    if request.get('test_only'):return
    if collection.get('status')=='authorized_partial':
        from naver_partial_acceptance import validate_acceptance
        validate_acceptance(collection)
    if collection.get('status') not in ('completed','authorized_partial') or collection.get('source_url')!=request['product_info_url']:
        raise ValueError('completed matching collection required for writing history')
    remember(conn,collection['product_name'],request['product_info_url'])

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--initialize',action='store_true',help='add only the approved ledger table')
    ap.add_argument('--import-json',type=str,help='JSON array containing exactly the two business fields')
    ap.add_argument('--check-name');ap.add_argument('--check-url')
    args=ap.parse_args()
    from masbi_catalogue import connect_db
    with connect_db() as conn:
        if args.initialize:initialize(conn)
        if args.import_json:
            from pathlib import Path
            data=json.loads(Path(args.import_json).read_text())
            if not isinstance(data,list):raise ValueError('expected array')
            for r in data:
                if set(r)!= {'product_name','product_info_url'}:raise ValueError('exactly two business fields required')
                remember(conn,**r)
        if args.check_name or args.check_url:
            if not (args.check_name and args.check_url):raise ValueError('both name and URL required')
            print(json.dumps({'duplicate':duplicate(conn,args.check_name,args.check_url),'note':'DB absence alone is not proof of complete historical coverage; consult import audit'},ensure_ascii=False))
        else:print(json.dumps({'count':len(rows(conn)),'rows':rows(conn)},ensure_ascii=False,indent=2))

if __name__=='__main__':main()
