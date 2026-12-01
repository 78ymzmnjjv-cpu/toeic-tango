# Derive the claude.ai artifact page from the PWA index.html (strip the PWA-only parts). usage: build_artifact.py in out
import sys,re
s=open(sys.argv[1],encoding='utf8').read()
def cut(a,b,new=''):
    global s
    i=s.index(a);j=s.index(b,i)+len(b);s=s[:i]+new+s[j:]
cut('<!doctype html>','<meta charset="utf-8">\n','<meta charset="utf-8">\n')
cut('<meta name="viewport"','<link rel="icon" type="image/png" sizes="192x192" href="icon-192.png">\n','<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">\n')
i=s.index('</title>\n')+9;s=s[:i]+'<meta name="claude:viewport-fit-sides" content="cover">\n'+s[i:]
a='css2?family=Noto+Sans+JP';assert s.count(a)==1;s=s.replace(a,'css2?family=Nunito:wght@500..800&family=Noto+Sans+JP')
cut('\n\n/* PWA only: bundled latin fonts','html,body{overscroll-behavior-y:none}\n','\n')
a='</style>\n</head>\n<body>\n';assert s.count(a)==1;s=s.replace(a,'</style>\n')
a='const APP_BUILD=true;';assert s.count(a)==1;s=s.replace(a,'const APP_BUILD=false;')
i=s.index('<script>\n// PWA only: offline cache');s=s[:i]+'\n'
open(sys.argv[2],'w',encoding='utf8').write(s)
